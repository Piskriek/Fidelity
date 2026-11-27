-- Kinematics.lua - records opt-in position and movement observations.
-- Map positions are fractions, not yards. No FTLE is measured here.

local ADDON_NAME, ns = ...
local Kinematics = {}
ns.Kinematics = Kinematics

local function IsFinite(value)
    return type(value) == "number" and value == value and value ~= math.huge and value ~= -math.huge
end

-- A prolonged gap or an unavailable map reading breaks the position stream.
-- Sampling is nominally 20 Hz; the five-tick allowance is a conservative
-- continuity guard, not a calibrated movement or cheating threshold.
local MAX_POSITION_GAP_MS = 250
local positionGap = false
local lastPositionMs = nil

function Kinematics:Reset()
    positionGap = false
    lastPositionMs = nil
end

local function MarkPositionGap()
    if #FidelityWoW_Export.trajectory > 0 then positionGap = true end
end

function Kinematics:OnMovementStateChange(isMoving, timeMs)
    if not FidelityWoW_Config or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end
    local speed = GetUnitSpeed("player")
    local event = {
        t = timeMs,
        state = isMoving and "START" or "STOP",
        speed = IsFinite(speed) and speed or nil,
        segment = FidelityWoW_Telemetry.segment
    }
    table.insert(FidelityWoW_Export.movementEvents, event)
    if #FidelityWoW_Export.movementEvents > 100 then table.remove(FidelityWoW_Export.movementEvents, 1) end
end

function Kinematics:SampleTick(timeMs)
    if not FidelityWoW_Config or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end
    if not IsFinite(timeMs) then MarkPositionGap(); return end
    local speed = GetUnitSpeed("player")
    if IsFinite(speed) and speed >= 0 then FidelityWoW_Telemetry.lastSpeedYardsPerSec = speed end

    -- Do not fabricate (0,0) if the map API cannot provide a position.
    local mapID = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
    local pos = mapID and C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
    if not pos or not pos.GetXY then MarkPositionGap(); return end
    local x, y = pos:GetXY()
    if not IsFinite(x) or not IsFinite(y) or x < 0 or x > 1 or y < 0 or y > 1 then
        MarkPositionGap()
        return
    end
    if lastPositionMs and (timeMs <= lastPositionMs or timeMs - lastPositionMs > MAX_POSITION_GAP_MS) then
        positionGap = true
    end
    if positionGap then
        FidelityWoW_Telemetry.segment = (FidelityWoW_Telemetry.segment or 1) + 1
        positionGap = false
    end
    lastPositionMs = timeMs
    local point = {
        t = timeMs, x = x, y = y,
        speed = IsFinite(speed) and speed >= 0 and speed or nil,
        mapID = mapID, segment = FidelityWoW_Telemetry.segment
    }
    table.insert(FidelityWoW_Export.trajectory, point)
    if #FidelityWoW_Export.trajectory > 100 then table.remove(FidelityWoW_Export.trajectory, 1) end
    FidelityWoW_Export.trajectories = FidelityWoW_Export.trajectory
end

function Kinematics:PrintAudit()
    if not FidelityWoW_Config or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end
    local speed = FidelityWoW_Telemetry.lastSpeedYardsPerSec
    print("|cff00ffcc[Fidelity Movement Summary]|r")
    if speed then print(string.format("  Last reported speed: %.2f yards/sec", speed)) else print("  Speed: unavailable") end
    print(string.format("  Map position samples: %d (map fractions; scale is not supplied by the addon)", #FidelityWoW_Export.trajectory))
    print("  FTLE is not measured. No movement result establishes cheating or human play.")
end
