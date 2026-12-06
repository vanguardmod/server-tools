// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package rules

import (
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// g_customConfig (0.10.1) — port of check_custom_config in
// core/rules.py.
//
// ETLegacy's g_customConfig (engine default "defaultpublic") names a
// configs/<name>.config the game loads in G_InitGame, i.e. at every map
// start, after server.cfg ran; its `set` lines silently replace the cfg
// values (g_config.c G_configSet). The official servers lost the cup
// class limits and g_doWarmup that way after the first map change. The
// presets now write g_customConfig "" and this check warns when a cfg
// still lets defaultpublic run over values it sets.

// CustomConfigCvar is the cvar naming the .config file.
const CustomConfigCvar = "g_customConfig"

// DefaultPublicConfig is the only .config whose contents are known here
// (other names are not checked: their contents are unknown).
const DefaultPublicConfig = "defaultpublic"

// DefaultPublicValues is etmain/configs/defaultpublic.config as shipped
// with VanguardMod, limited to catalogue cvars, in file order. Must stay
// identical to DEFAULTPUBLIC_VALUES in core/rules.py (the parity goldens
// validate cfgs through both implementations and catch a drift).
var DefaultPublicValues = [][2]string{
	{"g_altStopwatchMode", "0"}, {"g_complaintlimit", "6"}, {"g_ipcomplaintlimit", "3"},
	{"g_doWarmup", "0"}, {"g_maxlives", "0"}, {"g_teamForceBalance", "1"},
	{"g_noTeamSwitching", "0"}, {"g_lms_teamForceBalance", "1"}, {"g_voiceChatsAllowed", "5"},
	{"g_warmup", "30"}, {"match_latejoin", "1"}, {"match_timeoutcount", "0"},
	{"match_warmupDamage", "0"}, {"team_maxplayers", "0"}, {"team_nocontrols", "1"},
	{"sv_allowDownload", "1"}, {"sv_floodProtect", "0"}, {"sv_fps", "20"},
	{"vote_limit", "5"}, {"team_riflegrenades", "1"}, {"g_pronedelay", "1"},
	{"g_shove", "60"}, {"g_antiwarp", "1"}, {"g_fixedphysics", "1"},
	{"g_fixedphysicsfps", "125"}, {"g_moverScale", "1.0"},
	{"skill_soldier", "20 50 90 140"}, {"skill_medic", "20 50 90 140"},
	{"skill_fieldops", "20 50 90 140"}, {"skill_engineer", "20 50 90 140"},
	{"skill_covertops", "20 50 90 140"}, {"skill_battlesense", "20 50 90 140"},
	{"skill_lightweapons", "20 50 90 140"},
	{"team_maxSoldiers", "-1"}, {"team_maxMedics", "-1"}, {"team_maxEngineers", "-1"},
	{"team_maxFieldops", "-1"}, {"team_maxCovertops", "-1"}, {"team_maxMortars", "-1"},
	{"team_maxFlamers", "-1"}, {"team_maxMachineguns", "-1"}, {"team_maxRockets", "-1"},
	{"team_maxRiflegrenades", "-1"}, {"team_maxAirstrikes", "0.0"}, {"team_maxArtillery", "0.0"},
	{"team_maxLandmines", "10"},
}

// CheckCustomConfig warns once when the effective g_customConfig is
// defaultpublic and the cfg sets cvars that file overrides to values
// that are neither their default nor the file's value.
//
// Effective name: the cfg's value, else the engine default — a cfg
// without the line still loads the file, which is the trap. Values
// equal to the default are skipped because the GUI validates every
// cvar, and an untouched form would otherwise list half the file.
func CheckCustomConfig(values *value.Values, db *catalog.DB) []issues.Issue {
	cc, ok := db.Lookup(CustomConfigCvar)
	if !ok {
		return nil
	}
	nameVal, set := values.Get(CustomConfigCvar)
	if !set {
		nameVal = cc.Default
	}
	name := pyfmt.Strip(nameVal.String())
	if pyfmt.Casefold(name) != DefaultPublicConfig {
		return nil
	}
	forced := map[string]string{}
	for _, kv := range DefaultPublicValues {
		forced[kv[0]] = kv[1]
	}
	var lost []string
	values.Each(func(cvar string, v value.Value) {
		want, isForced := forced[cvar]
		c, known := db.Lookup(cvar)
		if !isForced || !known {
			return
		}
		cur := Normalize(v, c.Type)
		if !cur.OK { // the type check already reports it
			return
		}
		if cur.Equal(Normalize(c.Default, c.Type)) || cur.Equal(Normalize(value.Str(want), c.Type)) {
			return
		}
		lost = append(lost, cvar)
	})
	if len(lost) == 0 {
		return nil
	}
	msg := pyfmt.MustFormat(i18n.T("g_customConfig \"{config}\" loads configs/{config}.config at every map start and "+
		"overrides {cvars} from this cfg; set g_customConfig \"\" to keep the cfg values"),
		map[string]string{"config": name, "cvars": strings.Join(lost, ", ")})
	return []issues.Issue{issues.New(msg, issues.Warning)}
}
