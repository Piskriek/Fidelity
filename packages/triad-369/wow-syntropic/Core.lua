-- Core.lua - local, opt-in telemetry collection.
-- SavedVariables are initialized after WoW loads them (ADDON_LOADED).

local ADDON_NAME, ns = ...
local FidelityWoW = CreateFrame("Frame", "FidelityWoWFrame")
ns.FidelityWoW = FidelityWoW

local initialized = false
local lastUpdateMs = nil

local function ResetModuleState()
    if ns.Kinematics and ns.Kinematics.Reset then ns.Kinematics:Reset() end
    if ns.SomaticFlow and ns.SomaticFlow.Reset then ns.SomaticFlow:Reset() end
    lastUpdateMs = nil
end

local function ClearCollectedData()
    -- Replace the entire tables, including unknown/legacy keys. WoW writes the
    -- cleared SavedVariables on logout or reload, not immediately to disk.
    FidelityWoW_Export = {
        version = 4,
        trajectory = {},
        movementEvents = {},
        interrupts = {},
        castIntervals = {}
    }
    FidelityWoW_Export.trajectories = FidelityWoW_Export.trajectory
    FidelityWoW_Telemetry = {}
    ResetModuleState()
end

local function InitializeSavedVariables()
    if initialized then return end
    initialized = true
    if type(FidelityWoW_Config) ~= "table" then FidelityWoW_Config = {} end
    if type(FidelityWoW_Config.enabled) ~= "boolean" then FidelityWoW_Config.enabled = true end
    if type(FidelityWoW_Config.optIn) ~= "boolean" then FidelityWoW_Config.optIn = false end
    if type(FidelityWoW_Config.hudVisible) ~= "boolean" then FidelityWoW_Config.hudVisible = true end
    if type(FidelityWoW_Config.sampleRateHz) ~= "number" then FidelityWoW_Config.sampleRateHz = 20 end
    if not FidelityWoW_Config.optIn then ClearCollectedData() end
end

local function BeginSession()
    ClearCollectedData()
    if FidelityWoW_Config.optIn ~= true or FidelityWoW_Config.enabled ~= true then return end
    -- Identity and session start are gathered only after explicit consent.
    FidelityWoW_Telemetry.character = UnitName("player") or "Unknown"
    FidelityWoW_Telemetry.realm = GetRealmName() or "Unknown"
    FidelityWoW_Telemetry.sessionStart = time()
    FidelityWoW_Telemetry.ticks = 0
    FidelityWoW_Telemetry.segment = 1
end

local function RefreshHUD()
    if ns.UI and ns.UI.UpdateHUD then ns.UI:UpdateHUD() end
end

local function GetPrecisionTimeMs()
    return debugprofilestop and debugprofilestop() or (GetTime() * 1000)
end

function FidelityWoW:OnLoad()
    self:RegisterEvent("ADDON_LOADED")
    self:RegisterEvent("PLAYER_LOGIN")
    self:RegisterEvent("PLAYER_LOGOUT")
    self:RegisterEvent("COMBAT_LOG_EVENT_UNFILTERED")
    self:RegisterEvent("UNIT_SPELLCAST_SENT")
    self:RegisterEvent("UNIT_SPELLCAST_SUCCEEDED")
    self:RegisterEvent("PLAYER_STARTED_MOVING")
    self:RegisterEvent("PLAYER_STOPPED_MOVING")
    self:RegisterEvent("PLAYER_REGEN_DISABLED")
    self:RegisterEvent("PLAYER_REGEN_ENABLED")
    self:SetScript("OnEvent", self.OnEvent)
    self:SetScript("OnUpdate", self.OnUpdate)
    print("|cff00ffcc[Fidelity WoW]|r Loaded. Type |cffffcc00/fidelity|r for options.")
end

function FidelityWoW:OnEvent(event, ...)
    if event == "ADDON_LOADED" then
        local loadedAddon = ...
        if loadedAddon == ADDON_NAME then InitializeSavedVariables() end
        return
    end
    if event == "PLAYER_LOGIN" then
        InitializeSavedVariables()
        -- Start a fresh rolling session rather than mixing previous logins.
        BeginSession()
        if ns.UI and ns.UI.InitHUD then ns.UI:InitHUD() end
        RefreshHUD()
        if FidelityWoW_Config.optIn ~= true then
            print("|cff00ffcc[Fidelity WoW]|r Telemetry is off. Type |cffffcc00/fidelity optin|r to enable it.")
        end
        return
    end
    if not initialized or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end

    if event == "COMBAT_LOG_EVENT_UNFILTERED" then
        if ns.SomaticFlow and ns.SomaticFlow.OnCombatLogEvent then
            ns.SomaticFlow:OnCombatLogEvent(CombatLogGetCurrentEventInfo())
        end
    elseif event == "UNIT_SPELLCAST_SENT" or event == "UNIT_SPELLCAST_SUCCEEDED" then
        local unit, target, castGUID, spellID = ...
        if unit == "player" and ns.SomaticFlow then
            ns.SomaticFlow:OnPlayerCast(event, spellID, target, GetPrecisionTimeMs())
        end
    elseif event == "PLAYER_STARTED_MOVING" or event == "PLAYER_STOPPED_MOVING" then
        if ns.Kinematics then ns.Kinematics:OnMovementStateChange(event == "PLAYER_STARTED_MOVING", GetPrecisionTimeMs()) end
    elseif event == "PLAYER_REGEN_DISABLED" then
        FidelityWoW_Telemetry.inCombat = true
    elseif event == "PLAYER_REGEN_ENABLED" then
        FidelityWoW_Telemetry.inCombat = false
    end
end

function FidelityWoW:OnUpdate(elapsed)
    if not initialized or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end
    local nowMs = GetPrecisionTimeMs()
    if lastUpdateMs and nowMs >= lastUpdateMs and nowMs - lastUpdateMs < 50 then return end
    lastUpdateMs = nowMs
    FidelityWoW_Telemetry.ticks = (FidelityWoW_Telemetry.ticks or 0) + 1
    if ns.Kinematics and ns.Kinematics.SampleTick then ns.Kinematics:SampleTick(nowMs) end
    if ns.SomaticFlow and ns.SomaticFlow.ComputeFlowState then ns.SomaticFlow:ComputeFlowState(nowMs) end
    RefreshHUD()
end

SLASH_FIDELITY1 = "/fidelity"
SlashCmdList["FIDELITY"] = function(msg)
    InitializeSavedVariables()
    local cmd = string.lower(string.trim(msg or ""))
    if cmd == "toggle" then
        FidelityWoW_Config.hudVisible = not FidelityWoW_Config.hudVisible
        if ns.UI and ns.UI.ToggleHUD then ns.UI:ToggleHUD(FidelityWoW_Config.hudVisible) end
    elseif cmd == "optin" then
        if FidelityWoW_Config.optIn ~= true then
            FidelityWoW_Config.optIn = true
            BeginSession()
        end
        RefreshHUD()
        print("|cff00ffcc[Fidelity WoW]|r Telemetry opt-in enabled for this account.")
    elseif cmd == "optout" then
        FidelityWoW_Config.optIn = false
        ClearCollectedData()
        RefreshHUD()
        print("|cff00ffcc[Fidelity WoW]|r Telemetry stopped and current in-memory data cleared. Logout or reload to save the cleared state.")
    elseif cmd == "enable" then
        FidelityWoW_Config.enabled = not FidelityWoW_Config.enabled
        if FidelityWoW_Config.enabled and FidelityWoW_Config.optIn == true then
            if not FidelityWoW_Telemetry.sessionStart then
                BeginSession()
            else
                -- Mark a sampling gap; never infer an interval across a pause.
                FidelityWoW_Telemetry.segment = (FidelityWoW_Telemetry.segment or 1) + 1
                if #FidelityWoW_Export.castIntervals > 0 then
                    table.insert(FidelityWoW_Export.castIntervals, false)
                    if #FidelityWoW_Export.castIntervals > 100 then table.remove(FidelityWoW_Export.castIntervals, 1) end
                end
                ResetModuleState()
            end
        elseif not FidelityWoW_Config.enabled then
            ResetModuleState()
        end
        RefreshHUD()
        print(string.format("|cff00ffcc[Fidelity WoW]|r Sampling is %s.", FidelityWoW_Config.enabled and "enabled" or "paused"))
    elseif cmd == "audit" then
        if FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then
            print("|cff00ffcc[Fidelity WoW]|r Telemetry is paused; no audit is available.")
        else
            if ns.Kinematics and ns.Kinematics.PrintAudit then ns.Kinematics:PrintAudit() end
            if ns.SomaticFlow and ns.SomaticFlow.PrintAudit then ns.SomaticFlow:PrintAudit() end
        end
    else
        print("|cff00ffcc[Fidelity WoW Commands]|r")
        print("  /fidelity toggle - Show or hide the HUD")
        print("  /fidelity optin - Enable account telemetry collection")
        print("  /fidelity optout - Stop collection and clear current data")
        print("  /fidelity enable - Pause or resume sampling")
        print("  /fidelity audit - Show local descriptive summaries")
    end
end

FidelityWoW:OnLoad()
