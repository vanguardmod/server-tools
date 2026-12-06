// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/dialog"
	"fyne.io/fyne/v2/driver/desktop"
	"fyne.io/fyne/v2/storage"
	"fyne.io/fyne/v2/widget"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
)

// Menu bar and the file actions behind it (Python main_window menu +
// _import_cfg / _export_cfg). New compared to the Tk tool: loading a
// profile from a YAML file and saving the current values as a profile
// (owner request "profile load/save"; the Tk tool could only load the
// bundled profiles).
//
// Not ported: File -> "Reload cvars & profiles" (Ctrl+R). The Go binary
// embeds cvars.yaml and the profiles at build time, so there is nothing
// on disk to re-read; edit the YAML and rebuild instead.

// fileDialogSize: Fyne's file dialogs are drawn inside the window and
// open rather small by default.
var fileDialogSize = fyne.NewSize(900, 620)

func (u *ui) buildMenu() *fyne.MainMenu {
	find := fyne.NewMenuItem(i18n.T("Find cvar..."), u.focusSearch)
	// Menu shortcuts are window-wide in Fyne: the driver tries them
	// before the focused widget, so Ctrl+F (Cmd+F on macOS) reaches the
	// search even while the cursor is in an input field.
	find.Shortcut = &desktop.CustomShortcut{KeyName: fyne.KeyF, Modifier: fyne.KeyModifierShortcutDefault}
	quit := fyne.NewMenuItem(i18n.T("Quit"), func() { u.app.Quit() })
	quit.IsQuit = true
	quit.Shortcut = &desktop.CustomShortcut{KeyName: fyne.KeyQ, Modifier: fyne.KeyModifierShortcutDefault}
	file := fyne.NewMenu(i18n.T("File"),
		find,
		fyne.NewMenuItemSeparator(),
		fyne.NewMenuItem(i18n.T("Import server.cfg..."), u.importCfg),
		fyne.NewMenuItem(i18n.T("Export server.cfg..."), u.exportCfg),
		fyne.NewMenuItemSeparator(),
		quit,
	)

	var profItems []*fyne.MenuItem
	for _, p := range u.be.profiles {
		p := p
		profItems = append(profItems, fyne.NewMenuItem(
			fill(i18n.T("Load: {profile}"), "profile", i18n.T(p.Label)),
			func() { u.loadProfile(p.Key) }))
	}
	profItems = append(profItems,
		fyne.NewMenuItemSeparator(),
		fyne.NewMenuItem(i18n.T("Load profile file..."), u.loadProfileFile),
		fyne.NewMenuItem(i18n.T("Save profile..."), u.saveProfileFile),
	)
	prof := fyne.NewMenu(i18n.T("Profile"), profItems...)

	var langItems []*fyne.MenuItem
	for _, code := range i18n.SupportedLanguages {
		code := code
		item := fyne.NewMenuItem(i18n.LanguageNames[code], func() { u.switchLanguage(code) })
		item.Checked = code == i18n.Language()
		langItems = append(langItems, item)
	}
	lang := fyne.NewMenu(languageMenuLabel, langItems...)

	help := fyne.NewMenu(i18n.T("Help"), fyne.NewMenuItem(i18n.T("About"), u.showAbout))
	return fyne.NewMainMenu(file, prof, lang, help)
}

// showInfo / showError are thin wrappers so every message box of the
// tool looks the same and has a translated title.
func (u *ui) showInfo(title, msg string) {
	dialog.ShowInformation(title, msg, u.win)
}

func (u *ui) showError(title string, err error) {
	// Not dialog.NewError: its title is a fixed "Error", the Tk tool
	// named the failed action ("Import failed").
	dialog.ShowInformation(title, err.Error(), u.win)
}

// openFile shows an "open" dialog filtered to exts and calls fn with the
// chosen path. Cancel calls nothing.
func (u *ui) openFile(exts []string, fn func(path string)) {
	d := dialog.NewFileOpen(func(r fyne.URIReadCloser, err error) {
		if err != nil {
			u.showError(i18n.T("Import failed"), err)
			return
		}
		if r == nil {
			return
		}
		path := r.URI().Path()
		_ = r.Close()
		fn(path)
	}, u.win)
	d.SetFilter(storage.NewExtensionFileFilter(exts))
	d.Resize(fileDialogSize)
	d.Show()
}

// saveFile shows a "save" dialog with a default file name and calls fn
// with the chosen path (Fyne already asked about overwriting).
func (u *ui) saveFile(name string, exts []string, fn func(path string)) {
	d := dialog.NewFileSave(func(w fyne.URIWriteCloser, err error) {
		if err != nil {
			u.showError(i18n.T("Export failed"), err)
			return
		}
		if w == nil {
			return
		}
		path := w.URI().Path()
		_ = w.Close()
		fn(path)
	}, u.win)
	d.SetFileName(name)
	d.SetFilter(storage.NewExtensionFileFilter(exts))
	d.Resize(fileDialogSize)
	d.Show()
}

// importCfg reads a server.cfg into the editor.
func (u *ui) importCfg() {
	u.openFile([]string{".cfg"}, func(path string) {
		data, err := os.ReadFile(path)
		if err != nil {
			u.showError(i18n.T("Import failed"), err)
			return
		}
		parsed := u.be.parse(string(data))
		u.apply(parsed)
		u.profileName = "imported:" + filepath.Base(path)
		u.refreshPreview()
		u.showInfo(i18n.T("Import"), fill(i18n.T("Imported {count} cvars from\n{path}"),
			"count", strconv.Itoa(parsed.Len()), "path", path))
	})
}

// exportCfg writes the cfg (and, when ticked on the admin levels page,
// the levels file next to it).
func (u *ui) exportCfg() {
	u.saveFile("server.cfg", []string{".cfg"}, func(path string) {
		text := u.be.generate(u.collect(), u.profileName, !u.writeAll)
		if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
			u.showError(i18n.T("Export failed"), err)
			return
		}
		u.exportLevelsNextTo(path, func(levelsPath string) {
			if levelsPath != "" {
				u.showInfo(i18n.T("Export"), fill(i18n.T("Saved to\n{path}\nand the admin levels to\n{levels}"),
					"path", path, "levels", levelsPath))
				return
			}
			u.showInfo(i18n.T("Export"), fill(i18n.T("Saved to\n{path}"), "path", path))
		})
	})
}

// loadProfileFile applies a profile YAML from disk (PROFILE_FORMAT.md;
// "extends" may name a bundled profile).
func (u *ui) loadProfileFile() {
	u.openFile([]string{".yaml", ".yml"}, func(path string) {
		values, name, err := u.be.loadProfileFile(path)
		if err != nil {
			u.showError(i18n.T("Import failed"), err)
			return
		}
		u.apply(values)
		u.profileName = name
		u.refreshPreview()
		u.showInfo(i18n.T("Profile"), fill(i18n.T("Loaded profile {profile} ({count} cvars) from\n{path}"),
			"profile", name, "count", strconv.Itoa(values.Len()), "path", path))
	})
}

// saveProfileFile asks for a name and description, then writes the
// current values (only those that differ from the default) as a base
// profile YAML without "extends" - loadable again with "Load profile
// file..." (and valid for data/profiles/).
func (u *ui) saveProfileFile() {
	name := widget.NewEntry()
	name.SetText(defaultProfileTitle(u.profileName))
	desc := widget.NewEntry()
	items := []*widget.FormItem{
		widget.NewFormItem(i18n.T("Name"), name),
		widget.NewFormItem(i18n.T("Description"), desc),
	}
	d := dialog.NewForm(i18n.T("Save profile"), i18n.T("Save..."), i18n.T("Cancel"), items, func(ok bool) {
		if !ok {
			return
		}
		title := strings.TrimSpace(name.Text)
		if title == "" {
			title = "Custom"
		}
		data, err := u.be.writeProfile(title, strings.TrimSpace(desc.Text), u.collect())
		if err != nil {
			u.showError(i18n.T("Export failed"), err)
			return
		}
		u.saveFile(profileFileName(title), []string{".yaml", ".yml"}, func(path string) {
			if err := os.WriteFile(path, data, 0o644); err != nil {
				u.showError(i18n.T("Export failed"), err)
				return
			}
			u.showInfo(i18n.T("Export"), fill(i18n.T("Saved to\n{path}"), "path", path))
		})
	}, u.win)
	d.Resize(fyne.NewSize(480, 220))
	d.Show()
}

// defaultProfileTitle suggests a profile name from the current one: a
// bundled profile keeps its key, imports/custom start empty-ish.
func defaultProfileTitle(current string) string {
	if current == "" || current == "custom" || strings.HasPrefix(current, "imported:") {
		return "Custom"
	}
	return current
}

// profileFileName derives a safe file name ("my-cup.yaml") from a
// profile title: lower case, letters/digits kept, everything else one
// dash. The file name stem is the profile's lookup key (PROFILE_FORMAT),
// so it must not start with "_" (abstract base profiles do).
func profileFileName(title string) string {
	var b strings.Builder
	dash := false
	for _, r := range strings.ToLower(title) {
		if (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9') {
			b.WriteRune(r)
			dash = false
		} else if !dash && b.Len() > 0 {
			b.WriteByte('-')
			dash = true
		}
	}
	stem := strings.TrimRight(b.String(), "-")
	if stem == "" {
		stem = "profile"
	}
	return stem + ".yaml"
}
