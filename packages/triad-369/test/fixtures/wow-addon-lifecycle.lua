-- Mocked WoW APIs: exercises lifecycle and cache behavior, not a live client.
local addonDir, scenario = arg[1], arg[2]
assert(addonDir and scenario, "expected addon directory and scenario")

local clock, identityReads, speedReads = 100, 0, 0
local mapAvailable = false
local mapX, mapY = 0.4, 0.5
string.trim = function(s) return s:match("^%s*(.-)%s*$") end
SlashCmdList = {}
UIParent = {}

function CreateFrame(kind, name)
    local frame = { shown = true }
    function frame:RegisterEvent() end
    function frame:SetScript() end
    function frame:SetSize() end
    function frame:SetPoint() end
    function frame:SetMovable() end
    function frame:EnableMouse() end
    function frame:RegisterForDrag() end
    function frame:SetBackdrop() end
    function frame:SetBackdropColor() end
    function frame:SetBackdropBorderColor() end
    function frame:Hide() self.shown = false end
    function frame:Show() self.shown = true end
    function frame:IsShown() return self.shown end
    function frame:CreateFontString()
        return { SetPoint = function() end, SetText = function(self, text) self.text = text end }
    end
    if name then _G[name] = frame end
    return frame
end
function debugprofilestop()
    assert(FidelityWoW_Config.optIn == true and FidelityWoW_Config.enabled == true, "clock read while not collecting")
    return clock
end
function GetUnitSpeed()
    assert(FidelityWoW_Config.optIn == true and FidelityWoW_Config.enabled == true, "speed read while not collecting")
    speedReads = speedReads + 1
    return 7
end
function UnitGUID()
    assert(FidelityWoW_Config.optIn == true and FidelityWoW_Config.enabled == true, "GUID read while not collecting")
    return "Player-1"
end
function UnitName()
    assert(FidelityWoW_Config.optIn == true and FidelityWoW_Config.enabled == true, "name read without consent")
    identityReads = identityReads + 1
    return "MockCharacter"
end
function GetRealmName()
    assert(FidelityWoW_Config.optIn == true and FidelityWoW_Config.enabled == true, "realm read without consent")
    identityReads = identityReads + 1
    return "MockRealm"
end
function time()
    assert(FidelityWoW_Config.optIn == true and FidelityWoW_Config.enabled == true, "session time read without consent")
    return 1700000000
end
function CombatLogGetCurrentEventInfo() error("unexpected combat log read") end
C_Map = {
    GetBestMapForUnit = function() return 42 end,
    GetPlayerMapPosition = function()
        if not mapAvailable then return nil end
        return { GetXY = function() return mapX, mapY end }
    end
}

-- WoW loads the saved variables after the addon files and before ADDON_LOADED.
local ns = {}
for _, file in ipairs({"Core.lua", "Kinematics.lua", "SomaticFlow.lua", "UI.lua"}) do
    assert(loadfile(addonDir .. "/" .. file))("FidelityWoW", ns)
end
FidelityWoW_Config = { enabled = scenario ~= "disabled", optIn = scenario ~= "optout", hudVisible = true }
FidelityWoW_Export = { trajectory = { { x = 9, y = 9 } }, legacySecret = "old export" }
FidelityWoW_Telemetry = { character = "OldName", legacySecret = "old telemetry", ticks = 999 }
ns.FidelityWoW:OnEvent("ADDON_LOADED", "AnotherAddon")
ns.FidelityWoW:OnEvent("ADDON_LOADED", "FidelityWoW")
ns.FidelityWoW:OnEvent("PLAYER_LOGIN")

if scenario == "persisted" then
    assert(identityReads == 2 and FidelityWoW_Telemetry.character == "MockCharacter")
    assert(FidelityWoW_Telemetry.ticks == 0 and FidelityWoW_Telemetry.legacySecret == nil)
    assert(#FidelityWoW_Export.trajectory == 0 and FidelityWoW_Export.legacySecret == nil)
    print("persisted consent starts a fresh session")
    return
elseif scenario == "roundtrip" then
    -- This serializer is a test double, not WoW's actual persistence code.
    -- It emits numeric-keyed Lua tables and duplicates shared table aliases.
    local function serialize(value, stack)
        local kind = type(value)
        if kind == "string" then return string.format("%q", value) end
        if kind == "number" or kind == "boolean" then return tostring(value) end
        assert(kind == "table", "unsupported value in test serializer: " .. kind)
        assert(not stack[value], "cycle in SavedVariables")
        stack[value] = true
        local keys = {}
        for key in pairs(value) do table.insert(keys, key) end
        table.sort(keys, function(a, b)
            if type(a) == type(b) then return a < b end
            return type(a) == "number"
        end)
        local out = { "{" }
        for _, key in ipairs(keys) do
            table.insert(out, "[" .. serialize(key, stack) .. "]=" .. serialize(value[key], stack) .. ",")
        end
        table.insert(out, "}")
        stack[value] = nil
        return table.concat(out)
    end
    local function saveState(label)
        print("SAVED|" .. label .. "|account|FidelityWoW_Config = " .. serialize(FidelityWoW_Config, {}) ..
              "; FidelityWoW_Export = " .. serialize(FidelityWoW_Export, {}))
        print("SAVED|" .. label .. "|character|FidelityWoW_Telemetry = " .. serialize(FidelityWoW_Telemetry, {}))
    end

    mapAvailable = true
    for i = 0, 2 do
        clock = 100 + i * 100
        mapX = 0.4 + i * 0.0007
        ns.FidelityWoW:OnUpdate(0.05)
    end
    -- Exactly 250 ms remains in the same segment.
    clock = 550; mapX = 0.40315; ns.FidelityWoW:OnUpdate(0.05)
    for _, t in ipairs({1000, 2100, 3450, 4650, 6100, 7400, 8900, 10150, 11850}) do
        clock = t
        ns.FidelityWoW:OnEvent("UNIT_SPELLCAST_SUCCEEDED", "player", "mock-cast", 123)
    end
    local combatMode = "start"
    function CombatLogGetCurrentEventInfo()
        if combatMode == "start" then
            return 0, "SPELL_CAST_START", nil, "Enemy-1", "Enemy", 0, 0, nil, nil, 0, 0, 123, "Spell", 0
        end
        return 0, "SPELL_INTERRUPT", nil, "Player-1", "Player", 0, 0, "Enemy-1", "Enemy", 0, 0, 1766, "Kick", 0, 123, "Spell"
    end
    clock = 12000; ns.FidelityWoW:OnEvent("COMBAT_LOG_EVENT_UNFILTERED")
    combatMode = "interrupt"
    clock = 12200; ns.FidelityWoW:OnEvent("COMBAT_LOG_EVENT_UNFILTERED")
    ns.FidelityWoW:OnEvent("PLAYER_STARTED_MOVING")
    assert(#FidelityWoW_Export.trajectory == 4 and #FidelityWoW_Export.castIntervals == 8)
    assert(#FidelityWoW_Export.interrupts == 1 and #FidelityWoW_Export.movementEvents == 1)
    saveState("nominal")

    -- Repeated failed reads produce one gap, followed by a separate gap for
    -- invalid coordinates. Neither kind may be silently bridged.
    clock = 12300; mapAvailable = false; ns.FidelityWoW:OnUpdate(0.05)
    clock = 12360; ns.FidelityWoW:OnUpdate(0.05)
    clock = 12420; mapAvailable = true; mapX = 0.4028; ns.FidelityWoW:OnUpdate(0.05)
    saveState("gap")
    clock = 12500; mapX = -0.1; ns.FidelityWoW:OnUpdate(0.05)
    clock = 12600; mapX = 0.4035; ns.FidelityWoW:OnUpdate(0.05)
    saveState("invalid")
    -- Simulate missed OnUpdate ticks without a failed map read.
    clock = 12900; mapX = 0.4056; ns.FidelityWoW:OnUpdate(0.05)
    saveState("stutter")

    SlashCmdList.FIDELITY("enable")
    SlashCmdList.FIDELITY("enable")
    clock = 13000; mapX = 0.4063; ns.FidelityWoW:OnUpdate(0.05)
    saveState("paused")
    -- Opt-out must also reset the module's pending-gap state.
    clock = 13100; mapAvailable = false; ns.FidelityWoW:OnUpdate(0.05)
    SlashCmdList.FIDELITY("optout")
    saveState("optout")
    SlashCmdList.FIDELITY("optin")
    clock = 13200; mapAvailable = true; mapX = 0.405; ns.FidelityWoW:OnUpdate(0.05)
    saveState("reoptin")
    print("mocked addon exports serialized")
    return
elseif scenario == "disabled" then
    assert(identityReads == 0 and next(FidelityWoW_Telemetry) == nil)
    assert(FidelityWoWHUD.sampling.text == "Telemetry: paused")
    SlashCmdList.FIDELITY("enable")
    assert(identityReads == 2 and FidelityWoW_Telemetry.character == "MockCharacter")
    print("disabled sampling does not gather identity until enabled")
    return
end

-- Logged out / not opted in: no identity, event, position, speed or clock reads.
assert(identityReads == 0 and speedReads == 0)
assert(next(FidelityWoW_Telemetry) == nil)
assert(FidelityWoW_Export.legacySecret == nil and #FidelityWoW_Export.trajectory == 0)
assert(FidelityWoW_Export.trajectory == FidelityWoW_Export.trajectories)
assert(FidelityWoWHUD.sampling.text == "Telemetry: paused")
ns.FidelityWoW:OnUpdate(0.05)
ns.FidelityWoW:OnEvent("COMBAT_LOG_EVENT_UNFILTERED")
ns.FidelityWoW:OnEvent("PLAYER_STARTED_MOVING")
ns.Kinematics:SampleTick(100)
ns.SomaticFlow:ComputeFlowState(100)
SlashCmdList.FIDELITY("audit")
assert(identityReads == 0 and speedReads == 0 and next(FidelityWoW_Telemetry) == nil)

SlashCmdList.FIDELITY("optin")
assert(identityReads == 2 and FidelityWoW_Telemetry.character == "MockCharacter")
assert(FidelityWoW_Telemetry.realm == "MockRealm" and FidelityWoW_Telemetry.sessionStart == 1700000000)
clock = 100; ns.FidelityWoW:OnUpdate(0.05)
assert(FidelityWoW_Telemetry.ticks == 1 and #FidelityWoW_Export.trajectory == 0, "missing map position must not become (0,0)")
mapAvailable = true
clock = 160; ns.FidelityWoW:OnUpdate(0.05)
assert(#FidelityWoW_Export.trajectory == 1 and FidelityWoW_Export.trajectory[1].x == 0.4)
assert(FidelityWoW_Export.trajectory[1].segment == 1, "a missing first position must not create an empty segment")
assert(FidelityWoW_Telemetry.lyapunovFTLE == nil and FidelityWoW_Telemetry.kinematicAnomaly == nil)

for i = 1, 6 do ns.SomaticFlow:OnPlayerCast("UNIT_SPELLCAST_SUCCEEDED", 123, nil, i * 1000) end
ns.SomaticFlow:ComputeFlowState(6000)
assert(#FidelityWoW_Export.castIntervals == 5 and FidelityWoW_Telemetry.shannonEntropyBits == 0)
assert(FidelityWoW_Telemetry.lowCadenceVariability == true and FidelityWoW_Telemetry.rotationBotting == nil)

-- Pausing retains the export but clears volatile history; resumption marks the gap.
SlashCmdList.FIDELITY("enable")
assert(FidelityWoW_Config.enabled == false and FidelityWoWHUD.sampling.text == "Telemetry: paused")
local readsBefore = speedReads
clock = 6200; ns.FidelityWoW:OnUpdate(0.05)
assert(speedReads == readsBefore and #FidelityWoW_Export.trajectory == 1)
SlashCmdList.FIDELITY("enable")
assert(FidelityWoW_Config.enabled == true and FidelityWoW_Telemetry.segment == 2)
assert(FidelityWoW_Export.castIntervals[#FidelityWoW_Export.castIntervals] == false)
ns.SomaticFlow:OnPlayerCast("UNIT_SPELLCAST_SUCCEEDED", 123, nil, 7000)
assert(FidelityWoW_Export.castIntervals[#FidelityWoW_Export.castIntervals] == false, "cast cache crossed pause")
ns.SomaticFlow:OnPlayerCast("UNIT_SPELLCAST_SUCCEEDED", 123, nil, 8000)
clock = 8100; ns.FidelityWoW:OnUpdate(0.05)
assert(FidelityWoW_Export.trajectory[2].segment == 2)

local function castStart()
    ns.SomaticFlow:OnCombatLogEvent(0, "SPELL_CAST_START", nil, "Enemy-1", "Enemy", 0, 0, nil, nil, 0, 0, 123, "Spell", 0)
end
local function interrupt()
    ns.SomaticFlow:OnCombatLogEvent(0, "SPELL_INTERRUPT", nil, "Player-1", "Player", 0, 0, "Enemy-1", "Enemy", 0, 0, 1766, "Kick", 0, 123, "Spell")
end
clock = 9000; castStart()
FidelityWoW_Telemetry.legacySecret = "must clear"
FidelityWoW_Export.legacySecret = "must clear"
SlashCmdList.FIDELITY("optout")
assert(FidelityWoW_Config.optIn == false and next(FidelityWoW_Telemetry) == nil)
assert(FidelityWoW_Export.legacySecret == nil and #FidelityWoW_Export.trajectory == 0)
assert(#FidelityWoW_Export.interrupts == 0 and #FidelityWoW_Export.castIntervals == 0)
assert(FidelityWoW_Export.trajectory == FidelityWoW_Export.trajectories)
assert(FidelityWoWHUD.sampling.text == "Telemetry: paused" and FidelityWoWHUD.cadence.text == "Cadence entropy: n/a")
clock = 9100; ns.FidelityWoW:OnUpdate(0.05)
assert(identityReads == 2 and speedReads == readsBefore + 1)

-- Re-consent must not reuse enemy-cast or last-cast caches from before opt-out.
SlashCmdList.FIDELITY("optin")
assert(identityReads == 4 and FidelityWoW_Telemetry.ticks == 0)
clock = 9200; interrupt()
assert(#FidelityWoW_Export.interrupts == 0, "old enemy cast survived opt-out")
ns.SomaticFlow:OnPlayerCast("UNIT_SPELLCAST_SUCCEEDED", 123, nil, 9300)
assert(#FidelityWoW_Export.castIntervals == 0, "old cast timestamp survived opt-out")
ns.SomaticFlow:OnPlayerCast("UNIT_SPELLCAST_SUCCEEDED", 123, nil, 10300)
ns.SomaticFlow:OnPlayerCast("UNIT_SPELLCAST_SUCCEEDED", 123, nil, 15300)
assert(#FidelityWoW_Export.castIntervals == 2 and FidelityWoW_Export.castIntervals[2] == 5000, "pause lost from export")
ns.SomaticFlow:OnPlayerCast("UNIT_SPELLCAST_SUCCEEDED", 123, nil, 15000)
assert(FidelityWoW_Export.castIntervals[3] == false, "clock reset did not create a gap")
ns.SomaticFlow:OnPlayerCast("UNIT_SPELLCAST_SUCCEEDED", 123, nil, 16000)
assert(FidelityWoW_Export.castIntervals[4] == 1000)
clock = 16000; castStart()
clock = 16200; interrupt()
assert(#FidelityWoW_Export.interrupts == 1)
assert(FidelityWoW_Export.interrupts[1].confirmedInterrupt == true and FidelityWoW_Export.interrupts[1].reactionTimeMs == 200)
SlashCmdList.FIDELITY("optout")
assert(next(FidelityWoW_Telemetry) == nil and #FidelityWoW_Export.interrupts == 0)
print("consent, cleanup, cache and pause lifecycle passed")
