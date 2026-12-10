-- {{NAME}}: a starter mod made with Osta Mod Kit.
-- It adds one item, {{ITEM}}, and puts it on a shelf in the Estonian stores so you can buy it,
-- carry it home and find it again after a reload. Change the mesh, the price, the shop, then
-- make it yours.
local MODDIR = debug.getinfo(1, "S").source:match("^@(.*)Scripts") or ""
local function log(msg) print("[{{NAME}}] " .. msg .. "\n") end

local Assets = dofile(MODDIR .. "osta/assets.lua")
local W = dofile(MODDIR .. "osta/world.lua")

-- every class from the pak that can end up in a save gets its own number, forever
local ITEM = "/Game/Mods/{{ASSETS}}/Items/{{ITEM}}.{{ITEM}}_C"
local A = Assets.new({name = "{{NAME}}", items = {[{{ID}}] = ITEM}})

local SHOP, PRICE = "StoresNew", 2500   -- cents: 25,00 EUR

local function stockShop()
  if not W.isHost() then return end                                   -- in co-op the host owns the items
  for _, a in ipairs(FindAllOf("{{ITEM}}_C") or {}) do
    if W.alive(a) then return end                                     -- one is enough
  end
  local shelf = W.freeShelf(); if not shelf then return end
  local l = shelf:K2_GetActorLocation()
  if W.spawnItem(A.load(ITEM), {X = l.X, Y = l.Y, Z = l.Z + 10}, {price = PRICE}) then
    log("a fresh {{ITEM}} is on the shelf")
  end
end

-- check once per map, a few seconds after it loads (the save restores its items first)
local seenWorld, enteredAt
LoopInGameThreadWithDelay(1000, function()
  local ok, err = pcall(function()
    if not A.ready then return end
    local p = W.pc(); if not (p and p.Pawn and p.Pawn:IsValid()) then return end
    local wk = W.worldKey()
    if wk ~= seenWorld then seenWorld, enteredAt = wk, os.clock(); return end
    if enteredAt and os.clock() - enteredAt > 6 then
      enteredAt = nil
      if W.level() == SHOP then stockShop() end
    end
  end)
  if not ok then log("loop: " .. tostring(err)) end
end)

log("loaded")
