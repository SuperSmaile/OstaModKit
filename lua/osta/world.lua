-- Osta Mod Kit: small world helpers every mod ends up writing.
--
--   local W = dofile(MODDIR .. "osta/world.lua")
--   local p = W.pc()                      -- the local player controller (with a pawn)
--   W.level()                             -- "Home", "Pine", "StoresNew"...
--   W.spawnItem(cls, {X=..,Y=..,Z=..}, {price = 4500, buried = 30})
--   W.hint("[R]  Do the thing")           -- one line of text at the bottom of the screen, nil hides it
local W = {}

local function valid(o) return o ~= nil and o ~= false and o:IsValid() end
W.valid = valid
function W.GS() return StaticFindObject("/Script/Engine.Default__GameplayStatics") end
function W.KSL() return StaticFindObject("/Script/Engine.Default__KismetSystemLibrary") end

-- after a map change old controllers linger in memory, so prefer the one that owns a pawn
function W.pc()
  local best
  for _, p in ipairs(FindAllOf("PlayerController") or {}) do
    if p:IsValid() and p:IsLocalController() then
      local pawn = p.Pawn
      if pawn and pawn:IsValid() then return p end
      best = best or p
    end
  end
  return best
end

-- valid and not on its way out (the game parks dead actors at 0,0,0 until GC)
function W.alive(a)
  if not valid(a) then return false end
  local ok, dying = pcall(function() return a:IsActorBeingDestroyed() end)
  return not (ok and dying)
end

function W.level()
  local p = W.pc(); if not p then return "" end
  local ok, s = pcall(function() return W.GS():GetCurrentLevelName(p, true):ToString() end)
  return ok and s or ""
end

-- changes every time a map loads; compare it to know when to rebuild your per-map state
function W.worldKey()
  local p = W.pc(); local w = p and p:GetWorld()
  if not valid(w) then return "none" end
  local ok, addr = pcall(function() return w:GetAddress() end)
  return w:GetFullName() .. "@" .. tostring(ok and addr or "?")
end

function W.isHost()
  local p = W.pc(); if not p then return true end
  local ok, r = pcall(function() return W.KSL():IsServer(p) end)
  return (not ok) or r == true
end

local function quatYaw(yaw)
  local h = math.rad(yaw or 0) / 2
  return {X = 0, Y = 0, Z = math.sin(h), W = math.cos(h)}
end

-- opts.price: put it up for sale (cents). opts.buried: depth in cm, no physics, the game's shovel digs it up.
function W.spawnItem(cls, at, opts)
  opts = opts or {}
  if not valid(cls) then return nil end
  local z = at.Z - (opts.buried or 0)
  local xf = {Rotation = quatYaw(opts.yaw or math.random(0, 359)), Translation = {X = at.X, Y = at.Y, Z = z}, Scale3D = {X = 1, Y = 1, Z = 1}}
  local a = W.GS():BeginDeferredActorSpawnFromClass(W.pc():GetWorld(), cls, xf, 1, nil, 0)
  if opts.price then pcall(function() a.IsForSale = true; a.SellingPrice = opts.price end) end
  W.GS():FinishSpawningActor(a, xf, 0)
  pcall(function() a:SetCurrentPrice() end); pcall(function() a:RefreshPriceTag() end)
  if opts.buried then pcall(function() a.RootMesh:SetSimulatePhysics(false) end) end
  return a
end

-- a free shop shelf (SellingSlot_C with nothing on it), or nil
function W.freeShelf()
  local taken = {}
  for _, it in ipairs(FindAllOf("ItemParent_C") or {}) do if valid(it) then taken[#taken + 1] = it:K2_GetActorLocation() end end
  local free = {}
  for _, s in ipairs(FindAllOf("SellingSlot_C") or {}) do
    if valid(s) then
      local l, busy = s:K2_GetActorLocation(), false
      for _, q in ipairs(taken) do
        if (q.X - l.X) ^ 2 + (q.Y - l.Y) ^ 2 + (q.Z - l.Z) ^ 2 < 80 ^ 2 then busy = true; break end
      end
      if not busy then free[#free + 1] = s end
    end
  end
  return #free > 0 and free[math.random(#free)] or nil
end

-- ===== hint line, styled like the game's own prompts =====
local ui
local function ucls(n) return StaticFindObject("/Script/UMG." .. n) end
local function build(p)
  local WBL = StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary")
  local uw = WBL:Create(p, ucls("UserWidget"), p)
  local tree = uw.WidgetTree
  local canvas = StaticConstructObject(ucls("CanvasPanel"), tree); tree.RootWidget = canvas
  local bg = StaticConstructObject(ucls("Border"), tree)
  bg:SetBrushColor({R = 0, G = 0, B = 0, A = 0.55})
  pcall(function() bg:SetPadding({Left = 18, Top = 8, Right = 18, Bottom = 8}) end)
  local tb = StaticConstructObject(ucls("TextBlock"), tree)
  local f = StaticFindObject("/Game/Fonts/SimplexSans-Regular_Font.SimplexSans-Regular_Font")
  if valid(f) then pcall(function() tb.Font.FontObject = f; tb.Font.Size = 22 end) end
  tb:SetColorAndOpacity({SpecifiedColor = {R = 1, G = 1, B = 1, A = 1}, ColorUseRule = 0})
  pcall(function() tb:SetJustification(1) end)
  bg:SetContent(tb)
  local s = canvas:AddChildToCanvas(bg)
  pcall(function()
    s:SetAnchors({Minimum = {X = 0.5, Y = 1}, Maximum = {X = 0.5, Y = 1}})
    s:SetAlignment({X = 0.5, Y = 1}); s:SetAutoSize(true); s:SetPosition({X = 0, Y = -120})
  end)
  uw:AddToViewport(40)
  ui = {w = uw, bg = bg, t = tb, shown = nil, world = W.worldKey()}
end
function W.hint(text)
  local p = W.pc(); if not p then return end
  if ui and ui.world ~= W.worldKey() then ui = nil end   -- widgets die with the map
  if not (ui and valid(ui.w)) then if not text then return end; build(p) end
  if ui.shown == text then return end
  ui.shown = text
  pcall(function()
    if text then ui.t:SetText(FText(text)); ui.bg:SetVisibility(4) else ui.bg:SetVisibility(1) end
  end)
end

-- true once per key press (call it from a fast loop)
local held = {}
function W.pressed(key)
  local p = W.pc(); if not p then return false end
  local down = false
  pcall(function() down = p:IsInputKeyDown({KeyName = FName(key)}) end)
  local was = held[key]; held[key] = down
  return down and not was
end

return W
