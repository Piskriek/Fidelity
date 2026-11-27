-- SomaticFlow.lua - descriptive cast cadence and combat-log elapsed times.
-- The thresholds are illustrative, not proof of player identity or automation.

local ADDON_NAME, ns = ...
local SomaticFlow = {}
ns.SomaticFlow = SomaticFlow

local castIntervals = {}
local MAX_INTERVALS = 30
local lastCastTimeMs = nil
local enemyCastStartTimes = {}
local SHORT_INTERVAL_MS = 60

local function IsFinite(value)
    return type(value) == "number" and value == value and value ~= math.huge and value ~= -math.huge
end

function SomaticFlow:Reset()
    castIntervals = {}
    lastCastTimeMs = nil
    enemyCastStartTimes = {}
    if type(FidelityWoW_Telemetry) == "table" then
        FidelityWoW_Telemetry.shannonEntropyBits = nil
        FidelityWoW_Telemetry.lowCadenceVariability = nil
        FidelityWoW_Telemetry.apm = nil
        FidelityWoW_Telemetry.lastInterruptElapsedMs = nil
        FidelityWoW_Telemetry.shortInterruptInterval = nil
    end
end

function SomaticFlow:OnCombatLogEvent(...)
    if not FidelityWoW_Config or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end
    local timestamp, subevent, _, sourceGUID, sourceName, sourceFlags, _, destGUID, destName, destFlags, _, spellID, spellName, _, extraSpellID, extraSpellName = ...
    if subevent == "SPELL_CAST_START" then
        if sourceGUID and sourceGUID ~= UnitGUID("player") then
            enemyCastStartTimes[sourceGUID] = {
                t = debugprofilestop and debugprofilestop() or (GetTime() * 1000),
                spellName = spellName
            }
        end
    elseif subevent == "SPELL_INTERRUPT" and sourceGUID == UnitGUID("player") then
        local enemyCast = destGUID and enemyCastStartTimes[destGUID]
        if enemyCast then
            local nowMs = debugprofilestop and debugprofilestop() or (GetTime() * 1000)
            local elapsedMs = nowMs - enemyCast.t
            enemyCastStartTimes[destGUID] = nil
            if not IsFinite(elapsedMs) or elapsedMs < 0 then return end
            FidelityWoW_Telemetry.lastInterruptElapsedMs = elapsedMs
            FidelityWoW_Telemetry.shortInterruptInterval = elapsedMs < SHORT_INTERVAL_MS
            table.insert(FidelityWoW_Export.interrupts, {
                -- Historical field name: elapsed between observed events, not
                -- a measurement of when a human perceived or reacted to them.
                reactionTimeMs = elapsedMs,
                confirmedInterrupt = true,
                spellName = spellName,
                interruptedSpell = extraSpellName or enemyCast.spellName
            })
            if #FidelityWoW_Export.interrupts > 50 then table.remove(FidelityWoW_Export.interrupts, 1) end
        end
    end
end

function SomaticFlow:OnPlayerCast(event, spellID, target, timeMs)
    if not FidelityWoW_Config or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end
    if event ~= "UNIT_SPELLCAST_SUCCEEDED" or not IsFinite(timeMs) then return end
    if lastCastTimeMs then
        local dt = timeMs - lastCastTimeMs
        if IsFinite(dt) and dt > 0 then
            -- Keep pauses in the exported sequence so conditional entropy does
            -- not invent a transition across a discarded out-of-combat gap.
            table.insert(FidelityWoW_Export.castIntervals, dt)
            if #FidelityWoW_Export.castIntervals > 100 then table.remove(FidelityWoW_Export.castIntervals, 1) end
            if dt >= 200 and dt <= 3500 then
                table.insert(castIntervals, dt)
                if #castIntervals > MAX_INTERVALS then table.remove(castIntervals, 1) end
            else
                castIntervals = {}
                FidelityWoW_Telemetry.shannonEntropyBits = nil
                FidelityWoW_Telemetry.lowCadenceVariability = nil
                FidelityWoW_Telemetry.apm = nil
            end
        else
            -- Clock resets or duplicate times are a gap, not an interval.
            table.insert(FidelityWoW_Export.castIntervals, false)
            if #FidelityWoW_Export.castIntervals > 100 then table.remove(FidelityWoW_Export.castIntervals, 1) end
            castIntervals = {}
            FidelityWoW_Telemetry.shannonEntropyBits = nil
            FidelityWoW_Telemetry.lowCadenceVariability = nil
            FidelityWoW_Telemetry.apm = nil
        end
    end
    lastCastTimeMs = timeMs
end

function SomaticFlow:ComputeFlowState(timeMs)
    if not FidelityWoW_Config or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end
    if #castIntervals < 5 then return end
    local bins = {}
    for _, dt in ipairs(castIntervals) do
        local bin = math.min(66, math.max(1, math.floor((dt - 200) / 50) + 1))
        bins[bin] = (bins[bin] or 0) + 1
    end
    local entropy = 0
    for _, count in pairs(bins) do
        local p = count / #castIntervals
        entropy = entropy - p * (math.log(p) / math.log(2))
    end
    FidelityWoW_Telemetry.shannonEntropyBits = tonumber(string.format("%.3f", entropy))
    FidelityWoW_Telemetry.lowCadenceVariability = entropy < 0.80
    FidelityWoW_Telemetry.apm = math.floor(60000 / castIntervals[#castIntervals])
end

function SomaticFlow:PrintAudit()
    if not FidelityWoW_Config or FidelityWoW_Config.enabled ~= true or FidelityWoW_Config.optIn ~= true then return end
    local entropy = FidelityWoW_Telemetry.shannonEntropyBits
    local elapsed = FidelityWoW_Telemetry.lastInterruptElapsedMs
    print("|cff00ffcc[Fidelity Cadence Summary]|r")
    if entropy then print(string.format("  Binned cadence entropy: %.3f bits", entropy)) else print("  Cadence entropy: unavailable (need 5 active intervals)") end
    if elapsed then print(string.format("  Last observed interrupt elapsed interval: %.1f ms", elapsed)) else print("  Interrupt elapsed interval: unavailable") end
    print("  These uncalibrated observations do not establish automation or human reaction time.")
end
