"""Apply selected upstream runtime updates without changing game assets or default key bindings."""
import json,subprocess
from pathlib import Path
root=Path("upstream")
plan=json.loads(Path("tools/upstream_updates.json").read_text())
allowed=("actors.cc","actorio.cc","actor_save_limits.h","effects.cc","effects.h","exult.cc","gamedat.cc","gamewin.cc","gamewin.h",
 "scene_layer.h","npcnear.cc","npcnear.h","conf/XMLEntity.cc","schedule.cc","shapeid.cc","files/msgfile.cc","gamemap.cc","objs/barge.cc","ios/GamePadView.m",
 "gumps/","imagewin/","shapes/","usecode/")
blocked=("data/","audio/","mapedit/","tools/","docs/",".github/","imagewin/tests/","imagewin/Makefile.am")
midi_failure_commit = "383d6bd8a88f458a1ca58e4261d56188e340c7ab"
midi_failure_path = "audio/midi_drivers/LowLevelMidiDriver.cpp"
for entry in plan["commits"]:
 sha=entry["sha"]
 files=subprocess.check_output(["git","diff-tree","--no-commit-id","--name-only","-r",sha],cwd=root,text=True).splitlines()
 paths=[p for p in files if p.startswith(allowed) and not p.startswith(blocked)]
 if sha == midi_failure_commit and midi_failure_path in files:
  paths.append(midi_failure_path)
 if not paths:continue
 patch=subprocess.check_output(["git","diff",sha+"^",sha,"--",*paths],cwd=root)
 subprocess.run(["git","apply","--check","-"],cwd=root,input=patch,check=True)
 subprocess.run(["git","apply","-"],cwd=root,input=patch,check=True)
 print(sha[:12],entry["title"],", ".join(paths))
for path in ("audio/Audio.cc","data/bg/defaultkeys.txt","data/si/defaultkeys.txt","cheat.cc"):
 subprocess.run(["git","diff","--exit-code","--",path],cwd=root,check=True)

# The physical pad and iOS virtual stick share the SDL axis path, rather
# than the upstream keyboard handlers. Keep their offsets relative to the
# current origin, and leave absolute touch destinations alone.
input_source = root / "exult.cc"
source = input_source.read_text()
for old, new in (
    ("start_actor(joy_aim_x, joy_aim_y, speed)", "start_actor_step(joy_aim_x, joy_aim_y, speed)"),
    ("(gwin->get_width() / 2) + aim_dx", "aim_dx"),
    ("(gwin->get_height() / 2) + aim_dy", "aim_dy"),
    ("relative to the center of the window (where the player is).",
     "relative to the actor or barge movement origin."),
):
    if source.count(old) != 1:
        raise RuntimeError("Missing unique SDL analogue steering hook: " + old)
    source = source.replace(old, new)
input_source.write_text(source)

# Read optional save data only after both bytes have arrived. Read2(stream)
# assumes a complete read, so it cannot safely probe a legacy save's EOF.
usecode = root / "usecode/ucinternal.cc"
source = usecode.read_text()
old = """\tconst int dead_cnt = little_endian::Read2(in);
\tfor (int d = 0; d < dead_cnt && in.good(); d++) {
\t\tActor* npc = gwin->get_npc(little_endian::Read2(in));"""
new = """\tunsigned char field[2];
\tif (!in.read(reinterpret_cast<char*>(field), sizeof(field))) {
\t\treturn;
\t}
\tconst int dead_cnt = little_endian::Read2(field + 0);
\tfor (int d = 0; d < dead_cnt && in.read(reinterpret_cast<char*>(field), sizeof(field)); d++) {
\t\tconst int npc_id = little_endian::Read2(field + 0);
\t\tActor* npc = npc_id > 0 ? gwin->get_npc(npc_id) : nullptr;"""
if source.count(old) != 1:
    raise RuntimeError("Missing upstream dead-party save reader")
usecode.write_text(source.replace(old, new))


# Korean notes already use legacy font bytes. The upstream reverse map is
# single-byte and must not reinterpret either half of a Korean glyph.
notebook = root / "gumps/Notebook_gump.cc"
source = notebook.read_text()
for old, new in (
    ('#include "fnames.h"', '#include "fnames.h"\n#include "font.h"'),
    ('\tfor (const char ch : text) {\n\t\tutf8.append(buf, translate_font_hex_to_utf8(static_cast<unsigned char>(ch), buf));\n\t}',
     """\tif (legacy_korean_font_available()) {
\t\tutf8 = text;
\t} else {
\t\tfor (const char ch : text) {
\t\t\tif (ch == '\\n' || ch == '\\r') {
\t\t\t\tutf8 += ch;
\t\t\t} else {
\t\t\t\tutf8.append(buf, translate_font_hex_to_utf8(static_cast<unsigned char>(ch), buf));
\t\t\t}
\t\t}
\t}"""),
    ('translate_usecode_text(text);',
     'if (!legacy_korean_font_available()) {\n\t\t\t\t\ttranslate_usecode_text(text);\n\t\t\t\t}'),
    ('get_font_map_use_special_chars());',
     '!legacy_korean_font_available() && get_font_map_use_special_chars());'),
):
    if old not in source:
        raise RuntimeError("Missing upstream notebook encoding hook: " + old)
    source = source.replace(old, new)
notebook.write_text(source)

# Port the SI Fixes #1015 wrapper around the existing functions. The installed
# Usecode still supplies their original behavior and localized dialogue.
path = root / "usecode/ucinternal.cc"
source = path.read_text()
anchor = "int depth;\n\tint oldstack;\n\tint chain;"
prisoner_fix = """// Keep the original functions and their translated text intact.
	if (Game::get_game_type() == SERPENT_ISLE) {
		constexpr int prisoner_freed = 812; // Same reserved flag as upstream SI Fixes.
		if (funcid == 0x8bb && eventid == egg_proximity && get_global_flag_bool(prisoner_freed)) {
			return false;
		}
		if (funcid == 0x91d) {
			if (auto* avatar = gwin->get_main_actor()) {
				Game_object_vector prisoners;
				avatar->find_nearby(prisoners, 528, 40, 8);
				for (const auto* prisoner : prisoners) {
					const auto pos = prisoner->get_tile();
					if (pos.tx >= 0x432 && pos.tx <= 0x439 && pos.ty >= 0x3e4 && pos.ty <= 0x3eb && pos.tz == 0) {
						set_global_flag(prisoner_freed, true);
						break;
					}
				}
			}
		}
	}

	"""
if source.count(anchor) != 1:
    raise RuntimeError("Missing unique Usecode call hook")
path.write_text(source.replace(anchor, prisoner_fix + anchor))
