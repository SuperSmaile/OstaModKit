-- Osta Mod Kit: getting your pak's classes into the game and into the save files.
--
--   local Assets = dofile(MODDIR .. "osta/assets.lua")
--   local A = Assets.new({
--     name  = "MyMod",
--     items = { [991001] = "/Game/Mods/MyModAssets/Items/MyCrate.MyCrate_C" },
--   })
--   A.onReady(function() log("classes loaded") end)
--   local cls = A.load(A.items[991001])
--
-- Three things this takes care of, each one learned the hard way:
--   1. UE4SS LoadAsset cannot see pak mods (it asks the game's asset registry), so we go through
--      AssetRegistryHelpers.GetAsset the way BPModLoaderMod does.
--   2. Osta saves an item as a number (OstaFunctionLibrary ItemToID / IDToItem) and a player car as a
--      number too (GetVehicles). We answer only for our own numbers, so other mods hooking the same
--      functions keep working.
--   3. Loaded classes are parked in GameInstance.ReferencedObjects. Without that the GC drops them on a
--      map change, and loading one inside the IDToItem hook in the middle of a level load freezes the game.
--
-- Pick your numbers once and never change them after release: they end up in players' saves.
-- Taken so far: 990001 (LARP-Together), 990011-990036 + 990101-990113 (ZIS-5), 990201-990203 (LARP Radio).
local M = {}

local LIB = "/Game/OstaFunctionLibrary.OstaFunctionLibrary_C"
local ARH

local function classPath(c) return (c:GetFullName():gsub("^%S+%s+", "")) end

function M.load(path)
  local o = StaticFindObject(path)
  if o and o:IsValid() then return o end
  ARH = ARH or StaticFindObject("/Script/AssetRegistry.Default__AssetRegistryHelpers")
  local pkg, name = path:match("^(.-)%.([^%.]+)$")
  if not (ARH and pkg) then return nil end
  local ok, r = pcall(function() return ARH:GetAsset({PackageName = FName(pkg), AssetName = FName(name)}) end)
  if ok and r and r:IsValid() then return r end
  return nil
end

local function keepAlive(o)
  local gi = FindFirstOf("GameInstance")
  if not (gi and gi:IsValid()) then return false end
  local arr = gi.ReferencedObjects
  local full = o:GetFullName()
  for i = 1, #arr do
    local e = arr[i]
    if e and e:IsValid() and e:GetFullName() == full then return true end
  end
  arr[#arr + 1] = o
  return true
end

function M.new(opts)
  local A = {name = opts.name or "mod", items = opts.items or {}, vehicles = opts.vehicles or {}, extra = opts.extra or {},
             ready = false, waiting = {}}
  A.load = M.load
  local byItem, byCar = {}, {}
  for id, p in pairs(A.items) do byItem[p] = id end
  for id, p in pairs(A.vehicles) do byCar[p] = id end
  local function say(msg) print("[" .. A.name .. "] " .. msg .. "\n") end

  function A.idOf(cls)
    if not (cls and cls.IsValid and cls:IsValid()) then return nil end
    local ok, p = pcall(classPath, cls)
    return ok and byItem[p] or nil
  end

  local function hook()
    if not (StaticFindObject(LIB) and StaticFindObject(LIB):IsValid()) then return false end
    pcall(RegisterHook, LIB .. ":ItemToID", function(_, item, _, _, out)
      local id = A.idOf(item:get())
      if id then out:set(id) end
    end)
    -- never load anything in here (see 3 above): by now the classes are already in memory
    pcall(RegisterHook, LIB .. ":IDToItem", function(_, idp, _, _, out)
      local p = A.items[idp:get()]
      if not p then return end
      local c = StaticFindObject(p)
      if c and c:IsValid() then out:set(c) else say("class not loaded for save id " .. tostring(idp:get())) end
    end)
    if next(A.vehicles) then
      pcall(RegisterHook, LIB .. ":GetVehicles", function(_, idp, vp, _, vout, idout)
        local p = A.vehicles[idp:get()]
        if p then
          local c = StaticFindObject(p)
          if c and c:IsValid() then vout:set(c) end
        end
        local v = vp:get()
        if v and v.IsValid and v:IsValid() then
          local ok, cp = pcall(classPath, v)
          local vid = ok and byCar[cp]
          if vid then idout:set(vid) end
        end
      end)
    end
    return true
  end

  local function preload()
    local n, miss = 0, 0
    local all = {}
    for _, p in pairs(A.items) do all[#all + 1] = p end
    for _, p in pairs(A.vehicles) do all[#all + 1] = p end
    for _, p in ipairs(A.extra) do all[#all + 1] = p end
    for _, p in ipairs(all) do
      local c = M.load(p)
      if c then n = n + 1; pcall(keepAlive, c) else miss = miss + 1 end
    end
    if miss > 0 then say(miss .. " class(es) missing. Is the pak in Content\\Paks\\LogicMods?") end
    return n
  end

  function A.onReady(fn)
    if A.ready then fn() else A.waiting[#A.waiting + 1] = fn end
  end

  -- the function library shows up a little after the main menu, so keep knocking until it does
  LoopInGameThreadWithDelay(1000, function()
    if A.ready then return end
    local ok, done = pcall(hook)
    if not (ok and done) then return end
    A.ready = true
    say(preload() .. " class(es) loaded")
    for _, fn in ipairs(A.waiting) do pcall(fn) end
    A.waiting = {}
  end)
  return A
end

return M
