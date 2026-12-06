// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"net/url"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/canvas"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/dialog"
	"fyne.io/fyne/v2/widget"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
)

// Help -> About (Python gui/about.py): emblem, name, version, one-line
// description, project links, credits, licence.

// appName is a brand, identical in every language (not translated).
const appName = "VanguardMod Config Builder"

// creditLine: owner decision - shown exactly like this in every
// language, deliberately NOT translated; the handle is all lowercase.
const creditLine = "Created by wahke"

// licenseID is the SPDX id of this repository's licence.
const licenseID = "GPL-3.0-or-later"

// aboutLink is one "Label: link" row.
type aboutLink struct {
	label, text, url string
}

// aboutLinks returns the rows in display order, translated. Labels and
// the manual's link text are translated; URLs and host names are what
// the click opens and stay as they are.
func aboutLinks() []aboutLink {
	return []aboutLink{
		{i18n.T("Website"), "vanguardmod.com", "https://vanguardmod.com"},
		{i18n.T("Mod"), "github.com/vanguardmod/vanguard", "https://github.com/vanguardmod/vanguard"},
		{i18n.T("Server tools"), "github.com/vanguardmod/server-tools", "https://github.com/vanguardmod/server-tools"},
		{i18n.T("Manual"), i18n.T("Latest release"), "https://github.com/vanguardmod/docs/releases/latest"},
	}
}

func (u *ui) showAbout() {
	var objs []fyne.CanvasObject
	if logo := assetResource("emblem-128.png"); logo != nil {
		img := canvas.NewImageFromResource(logo)
		img.FillMode = canvas.ImageFillOriginal
		objs = append(objs, container.NewCenter(img))
	}
	title := canvas.NewText(appName, nil)
	title.TextStyle = fyne.TextStyle{Bold: true}
	title.TextSize = 20
	desc := widget.NewLabel(i18n.T("Generates and validates server.cfg files for VanguardMod."))
	desc.Alignment = fyne.TextAlignCenter
	objs = append(objs,
		container.NewCenter(title),
		widget.NewLabelWithStyle(fill(i18n.T("Version {version}"), "version", u.be.version), fyne.TextAlignCenter, fyne.TextStyle{}),
		desc,
		widget.NewSeparator(),
	)
	var linkRows []fyne.CanvasObject
	for _, l := range aboutLinks() {
		target, _ := url.Parse(l.url)
		linkRows = append(linkRows,
			widget.NewLabelWithStyle(l.label+":", fyne.TextAlignTrailing, fyne.TextStyle{}),
			widget.NewHyperlink(l.text, target))
	}
	objs = append(objs, container.NewCenter(container.NewGridWithColumns(2, linkRows...)), widget.NewSeparator())
	etl, _ := url.Parse("https://www.etlegacy.com")
	objs = append(objs,
		widget.NewLabelWithStyle(creditLine, fyne.TextAlignCenter, fyne.TextStyle{}),
		container.NewCenter(container.NewHBox(widget.NewLabel(i18n.T("Built on")), widget.NewHyperlink("ET: Legacy", etl))),
		widget.NewLabelWithStyle(fill(i18n.T("Licensed under {license}"), "license", licenseID), fyne.TextAlignCenter, fyne.TextStyle{}),
	)
	d := dialog.NewCustom(fill(i18n.T("About {app}"), "app", appName), i18n.T("OK"), container.NewVBox(objs...), u.win)
	d.Show()
}
