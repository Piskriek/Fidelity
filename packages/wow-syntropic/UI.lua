-- UI.lua - opt-in status and descriptive local observations.

local ADDON_NAME, ns = ...
local UI = {}
ns.UI = UI
local hudFrame

function UI:InitHUD()
    if hudFrame then return end
    hudFrame = CreateFrame("Frame", "FidelityWoWHUD", UIParent, "BackdropTemplate")
    hudFrame:SetSize(260, 115)
    hudFrame:SetPoint("TOPRIGHT", UIParent, "TOPRIGHT", -50, -250)
    hudFrame:SetMovable(true)
    hudFrame:EnableMouse(true)
    hudFrame:RegisterForDrag("LeftButton")
    hudFrame:SetScript("OnDragStart", hudFrame.StartMoving)
    hudFrame:SetScript("OnDragStop", hudFrame.StopMovingOrSizing)
    hudFrame:SetBackdrop({
        bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8", edgeSize = 1,
        insets = { left = 1, right = 1, top = 1, bottom = 1 }
    })
    hudFrame:SetBackdropColor(0.04, 0.06, 0.10, 0.85)
    hudFrame:SetBackdropBorderColor(0.0, 0.8, 0.7, 0.9)
    local title = hudFrame:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
    title:SetPoint("TOPLEFT", 10, -8)
    title:SetText("|cff00ffccFIDELITY|r |cffffffffLOCAL TELEMETRY|r")
    local sampling = hudFrame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    sampling:SetPoint("TOPLEFT", 10, -26)
    hudFrame.sampling = sampling
    local position = hudFrame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    position:SetPoint("TOPLEFT", 10, -42)
    hudFrame.position = position
    local cadence = hudFrame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    cadence:SetPoint("TOPLEFT", 10, -58)
    hudFrame.cadence = cadence
    local elapsed = hudFrame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    elapsed:SetPoint("TOPLEFT", 10, -74)
    hudFrame.elapsed = elapsed
    local footer = hudFrame:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    footer:SetPoint("BOTTOMLEFT", 10, 8)
    hudFrame.footer = footer
    if not FidelityWoW_Config.hudVisible then hudFrame:Hide() end
end

function UI:UpdateHUD()
    if not hudFrame then return end
    local active = FidelityWoW_Config.optIn == true and FidelityWoW_Config.enabled == true
    local telemetry = FidelityWoW_Telemetry or {}
    if not active then
        -- Clear any previously displayed values immediately on opt-out/pause.
        hudFrame.sampling:SetText("Telemetry: paused")
        hudFrame.position:SetText("Map samples: n/a")
        hudFrame.cadence:SetText("Cadence entropy: n/a")
        hudFrame.elapsed:SetText("Interrupt interval: n/a")
    else
        local count = FidelityWoW_Export and FidelityWoW_Export.trajectory and #FidelityWoW_Export.trajectory or 0
        local entropy = telemetry.shannonEntropyBits
        local interrupt = telemetry.lastInterruptElapsedMs
        hudFrame.sampling:SetText("Telemetry: collecting locally")
        hudFrame.position:SetText(string.format("Map samples: %d (unscaled)", count))
        hudFrame.cadence:SetText(entropy and string.format("Cadence entropy: %.2f bits", entropy) or "Cadence entropy: n/a")
        hudFrame.elapsed:SetText(interrupt and string.format("Interrupt interval: %.0f ms", interrupt) or "Interrupt interval: n/a")
    end
    hudFrame.footer:SetText("FTLE: not measured | Experimental only")
end

function UI:ToggleHUD(show)
    if not hudFrame then self:InitHUD() end
    if show then hudFrame:Show() else hudFrame:Hide() end
    self:UpdateHUD()
end
