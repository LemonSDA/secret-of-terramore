; Central constants of the patch: all tuning values in one place. Addresses of the builder regions must match
; tools/builder_manifest.json. tools/build.py and tools/ark_motion.py read the ARK_* values of this file (one "NAME =
; value" per line). The assembly sources (src/*.asm) that also use them are not part of this repository; their result
; is in the patch.

!dummy = 0                      ; asar needs at least one define in some versions

ARK_CODE = $F08000              ; patch code
ARK_META_BANK = $F00000         ; Ark metasprites (builder), packed, addressed by the scripts
ARK_META_SIZE = $4000
ARK_SCRIPT_BASE = $F0A000       ; Ark's animation scripts (builder), fixed slots (tools/ark_motion.py):
ARK_SCRIPT_SLOT = $0080         ; 0..47 copies of the boy's walk/run scripts (cutscenes, AI)
; 48..119 display scripts walk/run/skid (player control), 120..167 free, 168..191 combat hold scripts
; (ARK_HOLD_SLOT_BASE)
ARK_SCRIPT_SIZE = $6000
ARK_SCRIPT_COPIES = 48
; second script region (builder): combat copies, ARK_SCRIPT2_SLOT bytes per slot, $F2:0000-$F2:7FFF
ARK_SCRIPT2_BASE = $F20000
ARK_SCRIPT2_SIZE = $8000
; slots 0..31 charged attacks (tools/ark_motion.py), slot 32 = Ark's own FALL_1 script facing down (ARK_FALL_SCRIPT),
; slots 33..80 the first 48 combat copies, 81..127 free
ARK_SCRIPT2_SLOT = $0100
ARK_FALL_SCRIPT = $F22000       ; FALL_1 facing down, third somersault
ARK_FALL_PART2 = 25             ; after the sandpit's rise; offsets of part 2 (somersault 4, 3/49) and of the
ARK_FALL_PLAIN = 39             ; plain part (3/49, cadence 7/6/5 + 1); part 1 at 0 (tools/ark_poses.py)
ARK_SWIRL_EXIT_S = $C732EF      ; SWIRL_EXIT facing down (the rise of the spit-out, patched in place)...
ARK_SWIRL_EXIT_S_END = $C73312  ; ... up to here (exclusive)
ARK_TEXT = $F40000              ; moved dialogue texts (tools/ark_weapons.py; text pointer
ARK_TEXT_SIZE = $8000           ; third byte $9A = compressed, bank $C0 + 2 * $1A = $F4)
ARK_TITLE = $F48000             ; the four marquee tiles of the film title (builder,
ARK_TITLE_SIZE = $0400          ; tools/soe_title.py, src/title.asm; 4 x 129 bytes)
ARK_TN_SFX = 1                  ; Terranigma's jump, stab, slicer sounds (prototype, src/sfx.asm,
ARK_SFX = $F50000               ; tools/tn_sfx.py); 0: SoE's sound as before. ARK_SFX: builder region (sound lists, samples)
; the effect guard (builder rule tools/fx_guard.py): an effect $3E-$59 whose record, left in the sound RAM by an
; earlier music group, our list of the loaded group overwrote (Ark's samples, a replaced piece) is not played: silence
; instead of junk in the DSP and a stopped sound CPU
ARK_FX_GUARD = 1
ARK_SAND_PREV = $7FFE90         ; tile attribute (+$3C) of the last run tick
ARK_SAND_MIX = $7FFE92          ; this tick's and the last tick's attribute ORed (ark_sand_short)
; a run step shortened by the sand's current with no wall ahead does not end the run (src/motion.asm ark_sand_short)
ARK_RUN_SAND_ON = 1
; builder: 128 bytes per list, groups 1-70 at their number, Carltron's own list at ARK_FX_ALT_INDEX, Magmar's room's
; list at ARK_MAGMAR_GROUP
ARK_FX_TABLE = $F5C000
ARK_FX_GROUPS = 73
ARK_FX_ALT_INDEX = 71
ARK_FX_FIRST = $3E              ; the effects of the music groups: $3E-$59
ARK_FX_COUNT = 28
ARK_FX_MAGIC = $7FFE02          ; $A5F7 once the record list below is valid (a cold start leaves garbage)
ARK_FX_MAGIC_VALUE = $A5F7
ARK_FX_TB = $7FFE04             ; temp: the table offset of the loaded list
ARK_FX_S = $7FFE06              ; temp: record start
ARK_FX_E = $7FFE08              ; temp: record end
ARK_FX_C = $7FFE0A              ; temp: ranges left
ARK_FX_P = $7FFE0C              ; temp of the request check
ARK_FX_RES = $7FFE10            ; 3 bytes per effect: record start, length (0 none, $FF overwritten); to $7F:FE63
ARK_THRAXX_A = 1                ; Thraxx' room plays thraxx_A (tools/thraxx_music.py, builder rule); it replaces boss_b5
; builder region thraxx_music: load list and tracks of music $01 (Thraxx' room: Thraxx and Coleoptera)
ARK_THRAXX_LIST = $F60000
ARK_THRAXX_LIST_LEN = $4000
ARK_THRAXX_VOLUME = $6C         ; the recipe's `volume`: SoE's track volume on every track (command ED; $FF = full)
; Ivor Tower (music $34; Ebon Keep after the towns swap) plays ivor_A2 (tools/ivor_music.py, builder rule)
ARK_IVOR_A2 = 1
ARK_IVOR_LIST = $F64000         ; builder region ivor_music: load list and tracks of music $34, behind thraxx_music
ARK_IVOR_LIST_LEN = $4000
ARK_IVOR_VOLUME = $B6           ; the recipe's `volume`
; three places play pieces of Terranigma rebuilt with SoE instruments (tools/area_music.py, builder rule; recipes in
; music/recipes/)
ARK_AREA_MUSIC = 1
ARK_MARKET_LIST = $F68000       ; builder region market_music: music $14 (the market of Nobilia), markt37_A3
ARK_MARKET_LIST_LEN = $4000
ARK_MARKET_VOLUME = $9D         ; the recipe's `volume`
ARK_FLIGHT_LIST = $F6C000       ; builder region flight_music: music $0C (the flight with the windwalker), flug41_K8
ARK_FLIGHT_LIST_LEN = $4000
ARK_FLIGHT_VOLUME = $B0         ; the recipe's `volume`
ARK_ACT4_LIST = $F70000         ; builder region act4_music: music $1F (Omnitopia, Metroplex tunnels), akt437_A3
ARK_ACT4_LIST_LEN = $4000
ARK_ACT4_VOLUME = $9E           ; the recipe's `volume`
ARK_VOLCANO_LIST = $F74000      ; builder region volcano_music: music $06 (volcano rooms 1 and 2), vulkan37_A2
ARK_VOLCANO_LIST_LEN = $4000
ARK_VOLCANO_VOLUME = $B3        ; the recipe's `volume`
; Carltron's room $4A plays gaia_P1_A4 for music $10 (src/musicload.asm, a list of its own for group $11 on that map
; only), SoE's alarm $45 stays, and the boss row after the eight switches plays gaia_X2_A1 under music $44
; (tools/area_music.py places carltron_p1 and bossrush)
ARK_CARLTRON_MUSIC = 1
ARK_CARLTRON_MAP = $4A          ; Omnitopia, final boss room
ARK_CARLTRON_GROUP = $11        ; the group of music $10 (SoE's boss piece; table $81:99D8: group = music + 1)
ARK_CARLTRON_P1_GROUP = $91     ; the value $0E4B holds while the list of ARK_CARLTRON_P1_LIST is loaded (no real group)
; builder region carltron_p1_music: the list of group $11 with gaia_P1_A4 (never in SoE's table)
ARK_CARLTRON_P1_LIST = $F78000
ARK_CARLTRON_P1_LIST_LEN = $4000
ARK_CARLTRON_P1_VOLUME = $FF    ; the recipe's `volume`
ARK_BOSSRUSH_LIST = $F7C000     ; builder region bossrush_music: music $44 (the boss row after the switches), gaia_X2_A1
ARK_BOSSRUSH_LIST_LEN = $4000
ARK_BOSSRUSH_VOLUME = $BA       ; the recipe's `volume`
; the dog's pig race plays rennen43_A1 under music $41; SoE's fanfare $40 stays
ARK_RACE_LIST = $F80000         ; builder region race_music: music $41 (maps $62, $4E, $71), rennen43_A1
ARK_RACE_LIST_LEN = $4000
ARK_RACE_VOLUME = $61           ; the recipe's `volume`
; the Desert of Doom ($1B) and Magmar's room ($3F) play wueste47_A3w under music $0A (with the light wind 84 loaded
; shorter and two samples in the gap behind SoE's piece: recipe keys cut and gap); the jungles of Prehistoria ($38,
; $5B, $5C, $69) and Omnitopia's lit greenhouse ($44) play dschungel46_A1 under music $08
ARK_DESERT_LIST = $F84000       ; builder region desert_music: music $0A, wueste47_A3w
ARK_DESERT_LIST_LEN = $3C00     ; $4000 before; the last $400 bytes are ARK_MAGMAR_LIST
ARK_DESERT_GROUP = $0B          ; the group of music $0A (table $81:99D8)
; Magmar's room ($3F, music $0A only in the cutscene of the first visit) plays SoE's own desert piece: the patch loads
; ARK_MAGMAR_LIST there, SoE's list of the group with Ark's sounds as tools/tn_sfx.py wrote it (tools/area_music.py
; copies it with the desert's rule), and marks $0E4B with ARK_MAGMAR_GROUP (no real group: the next music start
; anywhere loads again)
ARK_MAGMAR_MUSIC = 1
ARK_MAGMAR_MAP = $3F
ARK_MAGMAR_GROUP = $48          ; = ARK_FX_GROUPS - 1 (the effect table's last entry)
ARK_MAGMAR_LIST = $F87C00       ; builder region (behind the desert's): 2 + 7 * records bytes
ARK_MAGMAR_LIST_LEN = $400
ARK_DESERT_VOLUME = $E9         ; the recipe's `volume`
; the jungle's piece plays under music $07 (tools/area_music.py PLACES "jungle"): the swamp $66, $65, $01, the volcano
; path $69, the east jungle $5B and the north jungle $41; music $08 stays SoE's
ARK_JUNGLE_LIST = $F88000       ; builder region jungle_music: music $07, t07_dschungel_J3_78
ARK_JUNGLE_LIST_LEN = $4000
ARK_JUNGLE_VOLUME = $75         ; the recipe's `volume`
; Ebon Keep's Tinker's room ($14) and fire pit ($39) play t43_amerika_C1_70 under music $37 (Terranigma's "American
; town", table entry 43, with SoE instruments and the courses)
ARK_AMERIKA_LIST = $F8C000      ; builder region amerika_music: music $37, t43_amerika_C1_70
ARK_AMERIKA_LIST_LEN = $4000
ARK_AMERIKA_VOLUME = $A4        ; the recipe's `volume`
; Crustacia's beach ($68) and the pirate ship inside ($30) play t14_schiff_C3_70 under music $13 (Terranigma's ship
; piece, table entry 14, with SoE instruments and the courses)
ARK_SCHIFF_LIST = $F90000       ; builder region schiff_music: music $13, t14_schiff_C3_70
ARK_SCHIFF_LIST_LEN = $4000
ARK_SCHIFF_VOLUME = $8B         ; the recipe's `volume`
; Ivor Tower's west square with the trailers ($62) and the trailers inside ($63) play t26_akkordeon_C2_70 under music
; $3B (Terranigma's music table entry 26)
ARK_AKKORDEON_LIST = $F94000    ; builder region akkordeon_music: music $3B, t26_akkordeon_C2_70 (parked, not built)
ARK_AKKORDEON_LIST_LEN = $4000
ARK_AKKORDEON_VOLUME = $AF      ; the recipe's `volume`
; the jingle of a night at an inn (music $1A, 9 script sites) plays t22_schlafen_C2_70 (Terranigma's music table entry
; 22)
ARK_SCHLAFEN_LIST = $F98000     ; builder region schlafen_music: music $1A, t22_schlafen_C2_70
ARK_SCHLAFEN_LIST_LEN = $4000
; the sleep scripts wait until the jingle has rung out. ARK_SLEEP_JINGLE_ARG: the argument of script command $33 for
; music $1A (two times the music table index $28). ARK_SLEEP_JINGLE_TICKS: logic ticks from the command $33 $50 to the
; fade-in / common script 0; measured in the game: the jingle's last chord has faded under -60 dBFS 7.5 s after its
; first note, its loop restarts at 8.5 s
ARK_SLEEP_JINGLE_ARG = $50
ARK_SLEEP_JINGLE_TICKS = 457
; the fade or music command that comes less than ARK_FIND_JINGLE_TICKS logic ticks after the item fanfare ($33 $78,
; music $3C) waits until they have passed. SoE's find scripts fade after a fixed wait made for SoE's own fanfare of
; 2.5 s, the new one sounds about 4 s. ARK_FIND_JINGLE_WAIT = 0: SoE's waits
ARK_FIND_JINGLE_WAIT = 1
ARK_FIND_JINGLE_TICKS = 250
ARK_SCHLAFEN_VOLUME = $7D       ; the recipe's `volume`
; Horace's camp ($2F) plays t47_camp_I2_71 under music $0F (SoE's camp piece with its lead in sections of SoE's own
; melody and of a Terranigma melody, table entry 47). SoE's track volumes stay, so there is no ARK_HORACE_VOLUME
ARK_HORACE_LIST = $F9C000       ; builder region horace_music: music $0F, t47_camp_I2_71
ARK_HORACE_LIST_LEN = $4000
; Bugmuck (outside $67, the BBM $16, bug room 2 $17) plays t12_amazonas_F2_73 under music $09 (Terranigma's "Under the
; Amazon", table entry 12). t12_amazonas_H2_75 replaces F2 (voice 0 quieter, volume $9D)
ARK_AMAZONAS_LIST = $FA0000     ; builder region amazonas_music: music $09, t12_amazonas_H2_75
ARK_AMAZONAS_LIST_LEN = $4000
ARK_AMAZONAS_VOLUME = $9D       ; the recipe's `volume`
; the fanfare for a find (music $3C, group $3D; 31 script sites on 21 maps) plays t51_fund_G4_74 (Terranigma's item
; jingle, table entry 51)
ARK_FUND_LIST = $FA4000         ; builder region fund_music: music $3C, t51_fund_G4_74
ARK_FUND_LIST_LEN = $4000
ARK_FUND_VOLUME = $E3           ; the recipe's `volume`
; Ivor Tower's east part (music $3E, group $3F; maps $70, $71, $72) plays lonely_halls_V5b_75 (way N: no `volume`, so
; no ARK_LONELY_VOLUME)
ARK_LONELY_LIST = $FA8000       ; builder region lonelyhalls_music: music $3E, lonely_halls_V5b_75
ARK_LONELY_LIST_LEN = $4000
ARK_SFX_SIZE = $10000
; SoE's sound driver image in the ROM (ARAM $0000 + this; found by content; the IPL uploads it at boot)
ARK_DRV_ROM = $C179E0
ARK_SPC_ROM = $F49000           ; the sound CPU's effect player (src/sfx_spc.asm, our own code, uploaded by the builder)
ARK_SPC_BASE = $24F0            ; its place in the sound RAM (jump table first: vm_poll, vm_start, vm_voice)
ARK_SPC_SIZE = $06A0            ; up to ARK_SPC_VARS
ARK_SPC_ROM2 = $F49700          ; a second block of the player's code...
ARK_SPC_BASE2 = $2070           ; ... where SoE's effect table was before tools/tn_sfx.py moved it (180 bytes, unused since)
ARK_SPC_SIZE2 = $00B4
; from here to the block's end the sequences of the effects loaded per music group (slider, hit, guard;
; tools/tn_sfx.py)
ARK_SPC_SEQ2 = $20C0
ARK_SPC_VARS = $2B90            ; the player's variables, then the tables placed by tools/tn_sfx.py (fixed addresses)
ARK_SPC_T_DUR = $2BF2           ; quantisation 8, velocity 16 bytes
ARK_SPC_T_PAN = $2C0A
ARK_SPC_T_LEN = $2C20
ARK_SPC_T_SEQ = $2C20           ; effect index -> sequence pointer
ARK_SPC_T_PITCH = $2C36
ARK_SPC_T_INS = $2CBA           ; 6 bytes per instrument
ARK_SPC_T_DIR = $2CD8           ; 4 bytes per sample number
ARK_SFX_FIRST = $5A             ; first dummy effect number
ARK_SFX_COUNT = 11              ; effects of the player (tools/tn_sfx.py EFFECTS_NEW + EFFECTS_GATED)
; the first 8 are always in the sound RAM; the other 3 only where the music group has room (bit in ARK_SPC_CAP)
ARK_SFX_BASE_COUNT = 8
ARK_SPC_CAP = $2BE7             ; ARK_SPC_VARS + $57: bits of the gated effects loaded with the current music group
ARK_SFX_JUMP = $5A              ; the new effect numbers (tools/tn_sfx.py NEW)
ARK_SFX_STAB = $5B
ARK_SFX_SLICER = $5C
ARK_SFX_LAND = $5D              ; the landing of a standing jump or a spinner
ARK_SFX_RUSH = $5E              ; every rushing cycle
ARK_SFX_SPIN = $5F              ; the spinner
ARK_SFX_BRAKE = $60             ; the skid
ARK_SFX_WALL = $61              ; a run stopped by a wall
ARK_SFX_SLIDER = $62            ; running jump attack (gated, Terranigma $03)
; $63 is reserved: the number and bit 1 of ARK_SPC_CAP stay unused, so the guard keeps $64 and its bit 2
; (tools/tn_sfx.py EFFECTS_GATED). A hit on Ark sounds as in SoE ($2A / $09).
ARK_SFX_GUARD = $64             ; guard block (gated, Terranigma $09; without room SoE's own sound)
; slider, ticks after its start: the jump sound (Terranigma $0E; SoE's driver answers 1 frame sooner, so the note
; starts in the same frame)...
ARK_SFX_SLIDER_JUMP = 1
ARK_SFX_SLIDER_DELAY = 5        ; ... its own sound (Terranigma $03, 4 frames after $0E); nothing follows on free ground
; ticks from the end of the jump to the landing sound (Terranigma: frame 61 against 59, tools measured)
ARK_SFX_LAND_DELAY = 2
; the standing jump's sound: tick t of the jump (Terranigma: t 4, measured; the running jump at once)
ARK_SFX_JUMP_TICK = 5
ARK_SPC_FIRST_NOTE = $10        ; the lowest note the effects use; the pitch table is copied from here on
; 1: the title screen shows "SECRET of TERRAMORE" and the version of src/version.txt (tools/soe_logo.py,
; src/logo.asm); 0: SoE's title screen
ARK_TITLE_LOGO = 1
; the layout of tools/soe_logo.py LAYOUTS (1: small T, 2: big T, 3: big T and "SECRET of" moved together, 4: as 3 with
; a tailed second R, 5-7: both R plain, the tail at the A, a gap between A and M of 1, 1, 2 pixels)
ARK_LOGO_LAYOUT = 7
; the A of tools/soe_logo.py a_letter (1: SoE's V turned by 180 degrees, thick right leg; 2: both legs thick; 0, 3:
; earlier shapes)
ARK_LOGO_A = 1
; builder region title_logo: the 37 tiles of the logo and the tile below it (129 bytes each), then the version line's
; tiles
ARK_LOGO = $F4A000
ARK_LOGO_VERSION = $F4B400      ; 16x16 sprite tiles (raw, 128 bytes each)
ARK_LOGO_SIZE = $1800           ; $1600 -> $1800 for seven version tiles ($F4:B600-$B7FF was free, $FF)
ARK_LOGO_VERSION_TILES = 7      ; the version line's 16x16 tiles (tools/soe_logo.py VERSION_N)
; builder region title_meta: SoE's two title metasprites with the version line's tiles, in the bank of Ark's
; metasprites (frame opcode ARK_FRAME_OPCODE)
ARK_TITLE_META = $F07800
ARK_TITLE_META_SIZE = $0100
; = ARK_TITLE_META+$F0 (src/logo.asm asserts it): the version line's two colours (builder, from SoE's title text
; palette)
ARK_LOGO_VERSION_COLOURS = $F078F0
ARK_TITLE_MAP = $61             ; SoE's map of the title screen ($7E:0ADB; "Opening - Scrolling over Machine")
; the version line's colours: OBJ palette 5 (SoE's title texts) colours 13 (soft edge) and 14 (letter), CGRAM 221 and
; 222; SoE's texts use colours 1-4 of the palette
ARK_VERSION_CGRAM = 221
ARK_FILM_TITLE = 1              ; 1: "THE BOX ARK SHOULDN'T OPEN"; 0: SoE's "THE LOST ADVENTURES OF VEXX"
ARK_CODE_LIMIT = $F0A000        ; the first code region ends before the script region (ARK_SCRIPT_BASE)
ARK_CODE2 = $F04000             ; second code region (spinner / slider), bank $F0 (JSR
ARK_CODE2_SIZE = $3000          ; to the other code) between the metasprites ($F00000-$F03FFF) and ARK_TABLES
ARK_HOLD_SLOT_BASE = 168        ; combat hold scripts (6 sets x 4 directions)
; Ark tiles (builder): 8x8 as mask 0 + 16 bytes twice (34 bytes), then 16x16 raw (128 bytes); pointers in $D8:0000 /
; $EC:0000
ARK_TILE_BASE = $F10000
ARK_TILE_SIZE = $10000          ; whole bank $F1 (recomposed stab/rush images need > 32 KiB)
; second tile bank (16x16 tiles: their source table's bank byte is bank - $D9 = $1A; Ark's image 8x8 tiles stay in
; bank $F1: the four skid dust 8x8 tiles after the 16x16 ones, bank byte $A2)
ARK_TILE2_BASE = $F30000
ARK_TILE2_SIZE = $10000
ARK_TILE_KEEP = $0800           ; bytes of bank $F1 left free (rom_space reserve): later tiles go to ARK_TILE2_BASE
ARK_FRAME_OPCODE = $2B          ; animation frame opcode redirected to ARK_META_BANK
ARK_RAM = $7FFF00               ; state of the movement and combat state machines (WRAM that SoE does not use)

; a run start in the facing is refused (walk instead) near the position where a step in that direction was stopped by
; a wall: within ARK_WALL_NEAR px on the facing's axis and ARK_WALL_ALONG px across (src/motion.asm ark_wall_ahead)
ARK_WALL_NEAR = 2
ARK_WALL_ALONG = 16

; --- Motion model, measured in Terranigma (J) --- Image cadence of the display scripts: frames per animation image
ARK_WALK_HOLD = 9               ; walk: 6 images x 9 frames
ARK_RUN_HOLD = 6                ; run: 6 images x 6 frames
; SoE's boy on the hot map $1B only yawns once after about 2 423 standing frames for 192 frames (measured; the heat
; costs him HP every 400 frames or so): at that point Ark is sick (Terranigma's 2/33: two images, 4 frames each), then
; the count starts again
ARK_HURL_TEXT = $15C0           ; the text of the desert secret (script $D7:84AF, offset into the text table $91:D000)
; ticks from loading the text until its box has closed (measured: loaded at frame 7635, closed by 7860)
ARK_HURL_DELAY = 220
ARK_HURL_TICKS = 72             ; Terranigma 2/33: 2 images of 4 frames, nine times
; --- Idle, measured in Terranigma (J): ---
ARK_IDLE_DELAY = 481            ; standing ticks before the idle starts (Terranigma: 481 frames of the stand image)
; the idle is drawn from the front only (Terranigma): Ark turns to face down (S) images and holds per step: table
; ark_idle_seq (src/motion.asm)
ARK_IDLE_FACING = 2
; Terranigma's town idle (no spear), measured: after the same 481 frames the rest image for 243-476 frames (random),
; then at random breathing (96) or blinking (144), again the rest image; SoE's zones without weapons ($23BF != 0)
; count as town
ARK_TOWN_REST_MIN = 243         ; shortest rest (frames)
ARK_TOWN_REST_SPAN = 234        ; rest = MIN + (random 0..SPAN-1): 243..476 as measured
ARK_SKID_HOLD = 16              ; skid: 1 image for the whole skid
; Walking (pixels per frame)
ARK_WALK_STEP_A = 1             ; straight: A, B, A, B... = 1.5 px/frame
ARK_WALK_STEP_B = 2
ARK_WALK_DIAG = 1               ; diagonal: 1 px on each axis per frame
; walk cycle (6 images x ARK_WALK_HOLD); facing left/right, the first frame of every cycle has no step (measured: 60,
; 114,...)
ARK_WALK_CYCLE = 54
; Running
ARK_RUN_STEP_LONG = 3           ; main axis: long, short, short... = 7/3 px/frame
ARK_RUN_STEP_SHORT = 2
ARK_RUN_CROSS = 1               ; steering: second direction across the run, px/frame
; second press of the same direction (from neutral) at most this many frames after the first press started
ARK_DBLTAP_WINDOW = 10
; full-speed frames after the (delayed) release: 8 from the release frame on the pad, one of them is the input delay
ARK_COAST_FRAMES = 7
ARK_SKID_FRAMES = 16            ; skid length (frames), movement from ark_skid_steps
ARK_SKID_MIN = 5                ; a held direction ends the skid after this many frames (-> walk)
!ark_skid_steps = 2,2,1,2,1,2,1,2,1,0,0,1,0,0,0,0; px per skid frame along the facing (15 px)
ARK_RUN_FLAG = $2262            ; run unlock: bit 1 (Jaguar Ring)
ARK_RUN_FLAG_BIT = $0002

; --- keys, stab, rushing, damage, knock-back --- Values measured in Terranigma (J); all in logic ticks
ARK_TABLES = $F07000            ; patch tables generated by tools/build.py (metasprite lists), up to ARK_WPAL
ARK_WPAL = $F07E00              ; a palette per SoE weapon (builder, ark_weapon_palettes), 32 bytes
; per weapon id / 2 (tools/ark_spear.py); SoE's palette loader reads pointers $7E00-$7FFF from bank $F0
; (src/spearcolor.asm)
ARK_WPAL_SIZE = $0200
; the palette of Ark's clone on map $1F (src/clone.asm, tools/ark_clone_palette.py)
ARK_CLONE = 1                   ; 0: the clone keeps SoE's palette pointer $B7EB
ARK_CLONE_PAL = $F07FE0         ; slot 15 of ARK_WPAL (the weapons use slots 1-13)
; the clone's running jump attack (slider) and slicer, src/clone.asm, scripts by tools/ark_clone_attack.py (Ark's
; images, Terranigma's path from Ark's tables)
ARK_CLONE_ATK = 1               ; 0: the clone attacks as in SoE only
ARK_CLONE_MAP = $1F             ; the Shape Lifters' bridge
ARK_CLONE_REC = $C73C           ; the boy's clone (NPC record $8E:C73C, entity +$60)
ARK_CLONE_PAUSE = 360           ; logic ticks from one attack's start to the next at least
ARK_CLONE_LINE = 8              ; same row / column: at most this many px across
ARK_CLONE_NEAR = 48             ; distance along the row / column
ARK_CLONE_FAR = 96
ARK_CLONE_SLIDER = $F25900      ; slots 89-104 of the second script region: the slider facing N, E, S, W (4 slots each)
ARK_CLONE_SLICER = $F26900      ; slots 105-112: the slicer facing N, E, S, W (2 slots each)
; slider script frame of the running jump's t = 0 (tools/ark_clone_attack.py CLONE_STOP + CLONE_RUNUP)
ARK_CLONE_JUMP_AT = 24
ARK_CLONE_SLIDE_AT = 33         ; ... of the slider's phase A (+ ARK_SLIDE_FROM)
ARK_CLONE_LUNGE_AT = 24         ; slicer script frame of the lunge's start
; the clone's charge at an attack's start (its own attacks only come at a full bar: their damage)
ARK_CLONE_CHARGE = $0400
ARK_KEY_ATTACK = $0080          ; A: attack, interaction in front of an interactive tile (SoE's check)
ARK_KEY_RUN = $4000             ; Y: run (press starts it, Terranigma); double tap stays
ARK_KEY_RING = $0040            ; X: opens Ark's ring; in the ring X switches to the dog's ring (SoE)
ARK_KEY_JUMP = $8000            ; B: jump
ARK_KEY_GUARD = $0020           ; L: guard
ARK_KEY_SNIFF = $0010           ; R: the dog sniffs (SoE: L or R, $8F:CFA5 / $8F:D0CA; L is the guard now)
ARK_KEY_MENU_OK = $8000         ; SoE's select key in the ring menu and the target selection (B)...
ARK_KEY_MENU_BACK = $4000       ; ... and its cancel key (Y); A is translated to OK, B to BACK there
; frames without a field tick ($0B19) that count as a menu (field: a tick every frame or every other frame;
; src/menu.asm)
ARK_MENU_NOTICK = 4
ARK_STAB_LEN = 16               ; stab: frames 0..15, then stand
; a turning direction held cuts a stab (no combo press in it) from this frame on (Terranigma: cut at frame 7 or later)
ARK_STAB_TURN_FROM = 7
ARK_STAB_HOLDS = 4              ; image of stab frame ct: ark_stab_image (4, 4, 2, 2, 4 frames)
; a press counts at least this many ticks after the last counted press, an earlier press is ignored and resets the
; combo count
ARK_PRESS_MIN_GAP = 5
ARK_RUSH_MAX_GAP = 9            ; counted presses at most this many ticks apart build the combo...
ARK_RUSH_PRESSES = 3            ; ... the 3rd one in a row starts the rushing
ARK_RUSH_IMAGES = 8             ; rushing: 8 images x 2 frames, on repeat the first image 3 frames
; another cycle needs this many counted presses since the last check (the press that starts the rushing counts for the
; first cycle)
ARK_RUSH_CONTINUE = 2
ARK_RUSH_HOLD = 2
ARK_RUSH_FIRST_REPEAT = 3
ARK_RUSH_TAIL = 1               ; after the last cycle Terranigma starts one more for 1 frame (image 0),
ARK_RUSHEND_LEN = 4             ; then stab image 0 for 4 frames, then stand
; stab started while walking, direction still held: 2 px in stab frames 4, 9 and 14 (ark_creep_frames)
ARK_CREEP_STEP = 2
; SoE lock counter: the target is free again after this + 1 ticks = 16 (Terranigma: Whisp 16, HuBall 18 ticks between
; hits)
ARK_REHIT_LOCK = 15
ARK_BOX_DY = 8                  ; Terranigma box y (relative to Ark's position) -> SoE box space
ARK_DMG_STAB_NUM = 1            ; A: Terranigma base factor of the stab/rushing (1.0)...
ARK_DMG_STAB_DEN = 1
ARK_DMG_GLOBAL_NUM = 1          ; ... times the global melee factor (start 1.0)
ARK_DMG_GLOBAL_DEN = 1
ARK_DMG_CHARGE = $0400          ; Ark's hits use the current charge in SoE's formula, at most this (ATK x 1)
; balance factors on top of Terranigma's per-move factors, applied to ATK like them (SoE then subtracts DEF/4, so a
; factor on ATK changes the damage more than its own size). Every normal stab sets the bar to 0 % and does SoE's level
; of the bar it had; at 100 % about a full hit of the boy; rushing does a fixed share of a full stab whatever the bar,
; more than a stab below 100 %, less than one at 100 %.
; 1: every combo stab, the release stab and every rushing cycle set the bar to 0 %; 0: they take ARK_STAB_COST
ARK_STAB_ZERO = 1
ARK_BAL_STAB_NUM = 1            ; the stab at 100 % (combo stab, release stab): ATK x 1, the boy's full hit
ARK_BAL_STAB_DEN = 1
ARK_BAL_STAB_LOW_NUM = 1        ; a stab below 100 %: on top of SoE's level (ATK/2 from 50 %, ATK/4 below)
ARK_BAL_STAB_LOW_DEN = 2
ARK_RUSH_CHARGE = $0400         ; rushing and its end hit with this charge whatever the bar (ATK x 1)...
ARK_BAL_RUSH_NUM = 1            ; ... times this factor on ATK...
ARK_BAL_RUSH_DEN = 1
ARK_RUSH_BASE_NUM = 1           ; ... and then this share of the base after DEF/4 (src/dmgbase.asm, hook $8F:C07E), so
ARK_RUSH_BASE_DEN = 5           ; rushing stays the same share of a full stab against every DEF
ARK_RUSH_ZERO_BAR = 1           ; the bar stays at 0 % while the rushing and its end run (no refill)
ARK_DMG_MIN_BASE = 2            ; Ark's hits: base (ATK' - DEF/4) at least this, so no hit does 0 ((3 x 1 + 2 r) / 4 can)
; a slicer triggered with the bar below ARK_SLICER_LOW_BELOW (SoE's lowest charge level, under 50 %) gets its base
; after DEF/4 times NUM / DEN
ARK_SLICER_LOW_BELOW = $0200
ARK_SLICER_LOW_NUM = 3
ARK_SLICER_LOW_DEN = 2
ARK_BAL_BIG_NUM = 4             ; slicer, spinner, slider
ARK_BAL_BIG_DEN = 3
; slicer and running jump attack (slider) half as strong at every bar level, the stab at 100 % (combo and release
; stab) 30 % stronger. All three act on the base after DEF/4, so the damage changes by exactly this factor.
ARK_BAL_SLICER_NUM = 1
ARK_BAL_SLICER_DEN = 2
ARK_BAL_SLIDER_NUM = 1
ARK_BAL_SLIDER_DEN = 2
ARK_BAL_STAB100_NUM = 13
ARK_BAL_STAB100_DEN = 10
; every hit on Ark passes SoE's hit chance ($8F:BA24); the jump's and the slicer's protection stay
ARK_NO_DODGE = 1
ARK_BAL_CHARGED2_Q = 6          ; SoE's charged attacks in quarters: level 2 (200 %): ATK x 2 x Q / 4...
ARK_BAL_CHARGED3_Q = 7          ; ... level 3 (300 %): ATK x 4 x Q / 4
ARK_CHARGED_SURE = 1            ; SoE's charged attacks of Ark skip SoE's hit chance like Ark's own hits (A); 0: SoE's
ARK_DMG_JUMP_NUM = 1            ; the jump attack keeps factor 1.0 (not a normal stab, not a big attack)
ARK_DMG_JUMP_DEN = 1
ARK_KNOCK_TRACK = 64            ; B: a target hit by Ark is tracked this many ticks (knock-back limit,
ARK_KNOCK_SLOTS = 4             ; hitstun end); slots for this many targets at once
; --- reaction of a target to Ark's hit per move --- Terranigma (J): stab, slicer and spinner push the target 16 px in
; 4 frames (SoE's first step phase gives the same speed), hitstun animation until about frame 18. SoE's own reaction:
; 80 px in 32 ticks, random wait 8..47 ticks.
ARK_KNOCK_STAB = 16             ; stab: knock-back at most this many px (SoE: 80)
; stab: the rest of the target's hit reaction (backward steps, random wait) is cut this many ticks after Ark's hit
; test
ARK_STUN_STAB = 18
ARK_KNOCK_RUSH = 16             ; rushing: as the stab (Terranigma measures no difference)
ARK_STUN_RUSH = 18
; --- jump, measured in Terranigma (J) ---
ARK_JUMP_LEN = 27               ; standing jump: ticks in the air (heights ark_jump_z)
ARK_JUMP_SAFE_FIRST = 6         ; protection (i-frame bit): ticks 6-22, height -16 or higher up (Terranigma:
ARK_JUMP_SAFE_LAST = 22         ; no contact hit there)
ARK_RJUMP_LEN = 25              ; running jump: ticks in the air (heights ark_rjump_z)
ARK_RJUMP_LAND = 7              ; then landing-run images, running on
ARK_RJUMP_SAFE_FIRST = 4        ; protection: ticks 4-17 (height -16 or higher up)
ARK_RJUMP_SAFE_LAST = 17
ARK_JUMP_IMG1 = 3               ; standing jump images: crouch ticks 0-2, rising 3-10, top 11-20, falling 21-26
ARK_JUMP_IMG2 = 11
ARK_JUMP_IMG3 = 21
ARK_JUMP_MOVE_FROM = 4          ; standing jump with a direction: moves from tick 4 (1, 2, 1, 2... px)
ARK_RJUMP_IMG1 = 7              ; running jump images: 0 ticks 0-6, 1 ticks 7-19, 2 ticks 20-24
ARK_RJUMP_IMG2 = 20
ARK_RJUMP_LAND_IMG1 = 4         ; landing-run: image 0 for 4 ticks, then image 1 for 3
; --- slicer (A while running or coasting), measured in Terranigma (J) --- 18 frames lunge with 3 px per frame (images
; 0,1,2,3,4,5,2,6,0 for 2 frames each), then the end image 7 frames with 1,2,1,2,1,2,1 px; box in frames 0-17 (per
; image) and a small one in frame 18; then stand / walk.
ARK_SLICER_LUNGE = 18           ; frames of the lunge
ARK_SLICER_STEP = 3             ; px per frame in the lunge
ARK_SLICER_LEN = 25             ; frames in all (lunge + 7 end frames)
ARK_KNOCK_SLICER = 16           ; target knock-back
ARK_STUN_SLICER = 18
ARK_SLICER_LOCK = 30            ; re-hit lock: Terranigma hits a target once per slicer (box 19 frames)
; --- spinner and slider, Terranigma (J): ---
ARK_SPIN_FROM = 10              ; A in the standing jump from this tick on: spinner (Terranigma: A 10-20 frames after B)
ARK_SPIN_TO = 20
ARK_SPIN_FIRST = 3              ; ticks of the spinner's image 0, then images 1-4 for 2 ticks each
ARK_SPIN_LAND = 4               ; landing images after the jump (spinnerland 0, 1: 2 ticks each)
ARK_SPIN_LOCK = 30              ; re-hit lock: one hit per target and spinner (Terranigma)
ARK_DMG_SPINNER_NUM = 5         ; damage factor 1.25 (terranigma.be; measured vs the HuBall 1.9 incl. its modifier)
ARK_DMG_SPINNER_DEN = 4
ARK_KNOCK_SPINNER = 16          ; target knock-back (Terranigma: 16 px as every move, L13)
ARK_STUN_SPINNER = 18
ARK_SLIDE_FROM = 9              ; A in the running jump from this tick on: slider (Terranigma: A 9-20 frames after B)
ARK_SLIDE_TO = 20
; an A press from this running-jump tick on stays pending while held (slider in the window, slicer after the
; landing-run); before it the take-off uses it up (Terranigma: A held from jump tick 0 or 1 gives no slider, from 2 on
; it does)
ARK_SLIDE_PEND_FROM = 2
ARK_SLIDE_A = 3                 ; phase A: image 0 (ticks)
ARK_SLIDE_B_MIN = 12            ; phase B: images 1-3, 1 tick each in a cycle, until jump tick ARK_SLIDE_C_TICK,
; at least ARK_SLIDE_B_MIN ticks (Terranigma: B = max(12, 30 - t) for the trigger tick t = 9..20)
ARK_SLIDE_C_TICK = 33
ARK_SLIDE_C = 16                ; phase C: images 4-7, 2 ticks each
; phase C at a wall ends with the first blocked tick of index >= this (Terranigma: 9 ticks of phase C at least)
ARK_SLIDE_C_WALL_MIN = 8
; the wall sound only if SoE's collision test finds the place this many px ahead blocked (a run step is at most 3 px)
ARK_WALL_PROBE = 3
; A starts the slicer from phase C tick 8 on (Terranigma); the press is seen after the slider tick counted !sv up:
; compared with !sv - !sb = tick + 1
ARK_SLIDE_SLICER_AT = 9
ARK_SLIDE_GLIDE = 2             ; px per tick along the facing in phases A and B (phase C: the run's steps)
ARK_SLIDE_LOCK = 40             ; re-hit lock: one hit per target and slider
ARK_DMG_SLIDER_NUM = 2          ; damage factor 2.0 (terranigma.be "Red"; measured vs the HuBall 2.0)
ARK_DMG_SLIDER_DEN = 1
ARK_KNOCK_SLIDER = 16           ; as every move (Terranigma's own value is not measured)
ARK_STUN_SLIDER = 18
ARK_DMG_SLICER_NUM = 3          ; damage factor 1.5 (Terranigma: slicer / stab = 1.5)
ARK_DMG_SLICER_DEN = 2
ARK_KNOCK_SOE = $7FFF           ; table value: SoE's knock-back (no limit)
ARK_STUN_SOE = 0                ; table value: SoE's hitstun (no cut)
ARK_STUN_SCAN = 12              ; bytes searched (from 5 before the script block) for C2 FC 1F lo hi C1
ARK_CLASS_BAZOOKA = $0006       ; weapon class $2360 of the bazooka: keeps SoE's attack (shot)
; --- charge bar model, SoE's own behaviour measured ---
; holding A charges above 100 % from this many ticks of holding on (the stab of the press, 16 frames, runs first)
ARK_CHARGE_HOLD = 17
ARK_CHARGE_FULL = $0400         ; 100 %: holding charges on only from here (SoE $8F:CD96)
ARK_CHARGE_OVER_SUB = 3         ; above 100 %: + ($8E:002E + type - this) per tick (boy 10 - 3 = 7, SoE)
; released from here on (level 2, 200 %): SoE's charged attack; released between 100 % and here: back to 100 % and a
; normal stab
ARK_CHARGE_FIRE = $0800
; below this state (standing, walking) a fresh press with the bar at ARK_CHARGE_FIRE or more (Energize) releases SoE's
; charged attack at once, as the boy's press
ARK_ENERGIZE_FIRE_ST = $0002
; 0 = running costs no charge and starts at any charge (the Jaguar Ring stays the condition), the bar refills as when
; walking; 1 = the old model below (SoE's drain)
ARK_RUN_COSTS = 0
; ARK_RUN_COSTS = 1: running: charge - this per tick, no refill (SoE $90:82A8); the first run tick halves it and takes
; 1 more (SoE); below 0: 0, the run ends
ARK_RUN_DRAIN = 4

; --- Ark is hit, measured in Terranigma (J) --- tick 0 = the tick of the hit (HP drop)
ARK_HIT_KNOCK_SPEED = 1         ; knock-back: px per tick, away from the attacker (4 directions)...
ARK_HIT_KNOCK_FIRST = 1         ; ... in ticks 1...
ARK_HIT_KNOCK_LAST = 10         ; ... to 10 (10 px)...
ARK_HIT_RISE_TICK = 27          ; ... and 1 px more in tick 27 (Terranigma's transition image $80E7)
ARK_HIT_STUN = 28               ; control back in tick 28 (stand, then walk/attack as usual)
ARK_HIT_IMG0 = 2                ; hit images (per facing): image 0 from tick 2 (4 ticks)...
ARK_HIT_IMG1 = 6                ; ... image 1 from tick 6 (6 ticks)...
ARK_HIT_IMG2 = 12               ; ... image 2 from tick 12 to 27 (16 ticks); ticks 0-1 keep the old image
ARK_HIT_BLINK_LAST = 26         ; body hidden in the even ticks 2..26 (the shadow stays), Terranigma
; attack property of the attacker (enemy stats +$30, the hit handler index of $8F:B5EB; soerominfo "Attack
; Properties"), up to this value
ARK_HIT_PROP_MAX = 28
; bit (property / 2) set: a normal hit, Ark reacts as in Terranigma: 0 normal, 14 mosquito, 18/20/22/24/28 damage +
; status (the status is set by the hit handler itself, e.g. poison $8F:B842); clear: SoE reacts, e.g. 12 grab
; (Carniflower eats the boy, Flowering Death), unknown values
ARK_HIT_PROPS_NORMAL = $5E81
ARK_IFRAMES = 42                ; invulnerable (+$14 bit 10) in ticks 0..42 after the hit, hit again from 43
ARK_BOY_SHADOWS = 9             ; number of entries in ark_boy_shadows (src/hit.asm)
ARK_SHADOW_DX = 0               ; Ark's shadow (ark_shadow_meta): x of the right tile, the left at -8...
ARK_SHADOW_DX_W = 2             ; the same for facing W (pixel box mirrored about the entity x)
ARK_SHADOW_DY = 0               ; ... and y of both, relative to the entity
; OBJ palette of Ark's shadow sprite: its colour 15 is the boy's shadow colour (black); Ark's palette 6 has no free
; colour
ARK_SHADOW_PALETTE = 7

; --- skid dust, measured in Terranigma (J); tiles by the builder, tools/ark_dust.py ---
ARK_DUST = 1                    ; 0: no dust
ARK_DUST_ID0 = $0042            ; 8x8 tile ids of the four images (tools/ark_dust.py DUST_IDS, consecutive)
ARK_DUST_IMAGE_TICKS = 3        ; ticks per image (Terranigma: 3 frames each)
ARK_DUST_LIFE = 12              ; ticks of a cloud (4 images)
ARK_DUST_FIRST = 1              ; skid index of the first cloud (Terranigma: skid frame 1); later ones in the skid...
ARK_DUST_PERIOD = 8             ; ... in the ticks with ($0B19 & (ARK_DUST_PERIOD-1)) = ARK_DUST_PHASE (Terranigma: a global
ARK_DUST_PHASE = 0              ; 8-frame counter; its phase against SoE's ticks is arbitrary)...
; ... when the last cloud started at least this many ticks before (Terranigma: chances 2-4 frames after the last were
; skipped, 6, 8, 10 taken; 5 not seen)
ARK_DUST_GAP = 6
; position of a cloud's tile (top left) when it appears, per facing of the skid, measured in Terranigma relative to
; the shadow tiles at the reference point of Ark's image. In SoE that point is Ark's entity position plus
; tools/ark_convert.py SOE_PIVOT (-1, -2); facing W the image is mirrored about the entity x, so the point is at x +
; 2.
; facing N, E, S: the point lies this many px left of the entity (x - 1; not written as a constant -1: asar 1.91
; assembles every constant whose value is -1 as $8000)
ARK_DUST_REF_LEFT = 1
ARK_DUST_REF_X_W = 2
ARK_DUST_REF_Y = -2
ARK_DUST_N_X = -4
ARK_DUST_N_Y = 2
ARK_DUST_E_X = -12
ARK_DUST_E_Y = 0
ARK_DUST_S_X = -4
ARK_DUST_S_Y = -8
ARK_DUST_W_X = 4
ARK_DUST_W_Y = 0

; --- guard (Terranigma (J): "Guard (R)") ---------------
ARK_GUARD_IMG0 = 2              ; images: 0 (with the X flash) for 2 ticks, 1 (body) for 1 tick, in a cycle
ARK_GUARD_CYCLE = 3
ARK_GUARD_PUSH = 2              ; a blocked attack pushes Ark back once by 2 px (Terranigma $85:F925)
ARK_GUARD_LOCK = 8              ; the blocked attacker cannot hit Ark for 8 ticks (Terranigma: $7F:1020 = 8)
ARK_GUARD_PROPS = ARK_HIT_PROPS_NORMAL; attack properties the guard can block (grabs and unknown ones not)
; Terranigma blocks attacks of enemies flagged "blockable" ($0004 bit 0): projectiles ($0004 bit 1) from every
; direction, the others when Ark faces the attacker's movement (3 of 8 directions, 135 degrees). SoE has no such
; flags:
; 1: SoE's attacks from the front are blocked (0: none, only ranged ones); only ranged attacks, from every direction
ARK_GUARD_FRONT = 0
ARK_GUARD_RANGED_ANY = 1        ; 1: ranged attacks (hit box far from the attacker) from every direction
ARK_GUARD_SFX = $0016           ; SoE sound effect of a block ($8C:82DC; 0: none)
ARK_GUARD_RANGE_DIST = 24       ; ranged: the box centre is at least this far (px, larger axis) from the attacker
ARK_GUARD_CONE_NUM = 12         ; front: attacker ahead and |side| * DEN <= ahead * NUM... (12/5 = 2.4 ~
ARK_GUARD_CONE_DEN = 5          ; tan 67.5 degrees: Terranigma's 135-degree front)

; side stairs like Terranigma (src/stairs.asm). SoE's terrain types of the tile attribute (+$3C bit $2000, low nibble;
; handlers $8F:ADB2 / $8F:ADD1) and the switch (0 = SoE's stepped stairs)
ARK_STAIRS = 1
ARK_STAIR_TYPE_RIGHT = 1        ; rises to the right (right / up = up the stair)
ARK_STAIR_TYPE_LEFT = 2         ; rises to the left (left / up = up the stair)

; slicer like Terranigma (src/slicer.asm). Terranigma measured: no contact hit from the A frame to slicer frame 34,
; the first at frame 37; re-slicing renews it (the bug: untouchable while re-slicing within about 35 frames); the
; slicer passes through enemies
ARK_SLICER_IFRAMES = 1          ; 0: no protection
; i-frame ticks set in the tick of the A press (next hit lands T + 36 + 2 = frame 37 of the slicer)
ARK_SLICER_SAFE = 36
ARK_SLICE_THROUGH = 1           ; 0: enemies' bodies stop the slicer as in SoE ($8F:B46D)
; the slicer and the slider pass only through bodies that Ark's attacks can hit (SoE's target mask, +$10 & $5006 = 0);
; objects (boulders, things on the ground) stop them as SoE stops the boy. 0: through every body
ARK_SLICE_ENEMIES_ONLY = 1
; every stab and rushing cycle requests SoE's grass cut ($90:85C1, the animation opcode $5B of the boy's attacks) when
; the boy's attack animation of the equipped weapon ($0A5E) has it: sword, axe, spear (not the bone crusher $3F7E, not
; the bazooka $3EEE; scanned in the original)
ARK_GRASS_CUT = 1               ; 0: Ark cuts no grass
ARK_GRASS_ANIM_SWORD = $3FFE
ARK_GRASS_ANIM_AXE = $407E
ARK_GRASS_ANIM_SPEAR = $40FE
; slicer, spinner and slider cut grass too (the same request at their start); 0: only the stab and rushing
ARK_GRASS_ALL_ATTACKS = 1
; slicer and slider: a second request this many ticks after the start (they move on: the slicer 3 px per tick for 18
; ticks), so that grass along the way is cut too
ARK_GRASS_RECUT_TICK = 9
; the dying list is kept over ticks without Ark's hook (the end of a stab) and only emptied on a map change or a cold
; start
ARK_DYING_KEEP = 1              ; 0: emptied on every tick without Ark's hook

; targets the player must knock back keep SoE's hit reaction (as for the boy) under Ark's hits
ARK_SOE_REACT_TYPES = 1         ; 0: every target gets Ark's knock-back
ARK_SOE_REACT_TYPE_1 = $DD7E    ; Bomb (Carltron's fight; soerominfo npcinfo #84)

ARK_POSE_SHADOW = 1             ; 0: script poses without a shadow opcode show no shadow
ARK_POSE_SHADOW_PTR = $CA10EB   ; the boy's stand shadow (stand scripts, ark_boy_shadows): ark_shadow_attr draws Ark's

ARK_SLIDE_PRESS_EARLY = 1       ; a new A press in the slider's phases A / B stays pending (slicer after it)
ARK_RUN_PEND_KEY = 1            ; the run after the start walk frame needs the run key still down

; run start next to an enemy and the running jump attack through enemies, measured in Terranigma: an enemy's body
; never refuses the run start; the slider passes through enemies; protected from jump frame 4 to about 4 frames after
; the slider's end
ARK_BODY_NOT_WALL = 1           ; 0: a step stopped by an enemy's body counts as a wall (no run start, the run ends)
ARK_SLIDE_THROUGH = 1           ; 0: enemies' bodies stop the slider
; the slicer's melee window ticks set at every slider step (protected until 4 ticks after it)
ARK_SLIDER_SAFE_TAIL = 4

; Ark's normal palette in every area (src/spearcolor.asm); 0: SoE's area palettes for the player (10/11: the builder's
; derived Ark palettes, tools/ark_area_palettes.py)
ARK_AREA_PAL_NORMAL = 1

; the slicer protects against melee and contact only. SoE: melee and shots both go through the hit test $8F:B5E6
; (handler call $8F:B6A1); a shot is a box far from its attacker (flower 34 px, Magmar's fire) or a thrown object of
; its own (Carltron's bomb, type $DD7E); enemy magic never goes there (bank $91 -> $8F:C0D3, which ignores the
; invulnerable bit $0400). The slicer's window is a counter of its own (no bit $0400), judged in the hook:
ARK_SLICER_MELEE_ONLY = 1       ; 0: the window blocks every attack of the hit test (bit $0400)
ARK_SLICER_RANGE_DIST = ARK_GUARD_RANGE_DIST; a box at least this far (px, larger axis) from its attacker is a shot
ARK_SLICER_GRAB_PROP = 12       ; attack property 12: a grab (Carniflower $D5B0, Flowering Death $D566; soerominfo npcinfo)
; Sterling and Timberdrake grab as in the original (their AI scripts test the reach every 30-60 frames of an attack
; phase and grab at the first hit), but after each grab (also Sterling's dive grab, which is only noted) no other grab
; for ARK_GRAB_PAUSE_TICKS logic ticks (src/grab.asm). The boy in the original is unchanged
ARK_GRAB_PAUSE_TICKS = 900      ; logic ticks ($0B19, 60 per second without lag): 15 s
ARK_GRAB_BANK = $99             ; script bank of both bosses' AI
ARK_GRAB_STERLING_GROUND = $9907; Sterling: opcode $09, not 0 = grab ($99:991E)
ARK_GRAB_TIMBERDRAKE = $D012    ; Timberdrake: opcode $09, not 0 = grab ($99:D029)
ARK_GRAB_STERLING_DIVE = $9BF7  ; Sterling: opcode $08, 0 = the dive grab follows ($99:9C07); never refused
; grabs work inside the slicer's window; 0: blocked as melee. Sterling and Timberdrake grab by script, not by the hit
; test
ARK_SLICER_GRAB_HITS = 1
ARK_PROJ_TYPE_1 = $DD7E         ; enemy types that are thrown objects (soerominfo npcinfo #84 "Bomb", Carltron)

; dying enemies do not block Ark (src/dying.asm); Terranigma measured: Ark walks through a dying HuBall; SoE blocks
; the player until the enemy's +$10 is cleared ($8F:B46D)
ARK_DYING_PASS = 1              ; 0: dying enemies block Ark as in SoE
ARK_DYING_SLOTS = 4             ; enemies at 0 HP tracked at once (more: the extra ones block as in SoE)
ARK_DYING_HEIGHT = $0800        ; height during Ark's step ($8F:B4DA: a difference of $230 or more does not block)

; every stab of the combo and every rushing cycle takes this from the bar ($0400 = 100 %); the damage uses the level
; before the cost (src/stab.asm). 0 = the stab costs nothing
ARK_STAB_COST = $0155

; victory pose after boss fights = wind-up, then the fist (Terranigma catalog 2/32, src/victory.asm,
; tools/ark_poses.py victory_script); only when the boss fanfare (music $36) plays
ARK_VICTORY = 1                 ; 0: SoE's RAISE pose as before (Ark's crouch / raised spear)
ARK_VICTORY_MUSIC = $36         ; script command $33 music of the boss fanfare (everscript FANFARE; item fanfare $78)
; script command $33 music of the boss explosion ($92:DF1C, everscript explode_boss): some bosses (Magmar) raise the
; weapon before their fanfare
ARK_VICTORY_MUSIC2 = $52
ARK_VICTORY_SCRIPT = $F25100    ; slot 81 of the second script region (ARK_SCRIPT2_BASE + 81 * ARK_SCRIPT2_SLOT)

; Pose B for important finds = Terranigma's "arms over the head" (catalog 0/30, item 0B, measured: $A4:B361 8 frames,
; $A4:B427 6, then $A4:B6AA / $A4:B6FA 7 / 7 four times, $B6FA held), src/victory.asm, tools/ark_poses.py find_script
ARK_FIND = 1                    ; 0: finds show Ark's RAISE images as before
; the fall into the machine on map $46 turns over the stand images
ARK_TURN = 1                    ; 0: the scene keeps SoE's animations (somersaults)
ARK_TURN_MAP = $46              ; the arrival in Omnitopia
ARK_TURN_SWIRL_EXIT = $418A     ; animation indices that show it there (tools/ark_poses.py POSES, in the table $C4:3C92)
ARK_TURN_FALL_2 = $41BE
ARK_TURN_FALL_1 = $41AA
ARK_FLIP_MAP = $69              ; the plate that throws Ark up: forward somersaults (src/victory.asm)
ARK_FLIP_SCRIPT = $F25400       ; slot 84 of the second script region (tools/ark_poses.py flip_script)
; Ark's death as in Terranigma, catalog 0/15 images 0-6, then image 7 lying (= 0/16), measured from the fatal hit;
; src/death.asm, tools/ark_poses.py death_script
ARK_DEATH = 1                   ; 0: SoE's hit script and SLEEP_DOWN at the game over as before
ARK_DEATH_SCRIPT = $F25500      ; slot 85 of the second script region: SoE's hit start (death check $4F) and image 0
; its lying part (ARK_DEATH_SCRIPT + tools/ark_poses.py DEATH_LIE_OFFSET), set at the game over
ARK_DEATH_LIE = $F25517
; Terranigma's hold frames of the images 0-6 (tn_ark_combat, HP 1, HuBall; $A4:AA79... $A4:ABA3)
ARK_DEATH_HOLD_0 = 16
ARK_DEATH_HOLD_1 = 8
ARK_DEATH_HOLD_2 = 5
ARK_DEATH_HOLD_3 = 5
ARK_DEATH_HOLD_4 = 8
ARK_DEATH_HOLD_5 = 12
ARK_DEATH_HOLD_6 = 8
ARK_DEATH_RUN = $D1E5           ; marker in !dd: the animation runs (any other value: it starts with the next fade tick)
; Terranigma's fall 0/19 and landing (0/20, 0/21, 0/22) in SoE's own animation slots (src/victory.asm ark_anim_start;
; tools/ark_poses.py wfall/wsit/wland_script)
ARK_WFALL = 1                   ; 0: FALL_1 there shows 3/49 as before, KNEEL the crouch, the slide's end the stand
ARK_WFALL_MAP1 = $6A            ; the waterfall after the river cutscene ($53)
ARK_WFALL_MAP2 = $16            ; the slide near Thraxx
ARK_WFALL_BEACH = $68           ; the beach after it
ARK_WFALL_KNEEL = $41C2         ; KNEEL (tools/ark_poses.py POSES)
ARK_WFALL_SCRIPT = $F25600      ; slot 86 of the second script region: 0/19 images 0, 1 in turn
ARK_WSIT_SCRIPT = $F25700       ; slot 87: sitting 0/21, standing up 0/22 (not started by the current patch)
; slot 88: the slide's end: the whole landing, crouch, sitting, standing up (63 frames), then SoE's walk; crouch,
; getting up as after sleeping, standing (31 frames), no sitting: the crouch in SoE's 9 frames of standing
ARK_WLAND_SCRIPT = $F25800
; its part after the cycle end signal (tools/ark_poses.py WLAND_LOOP), the script's loop address: no sitting (31
; frames) (getting up through the crouch and standing instead of 0/22, still 63 frames)
ARK_WLAND_LOOP = $F25820
; !lf ($7F:FE7C): FALL_1 started on the slide's map (any other value: none, e.g. after a cold start)
ARK_LF_FALL = $A501
; a death that starts in the fade (not at a hit, e.g. at the end of SoE's hit script): the fade's first tick comes 2
; frames after the frame that set $143C (measured, death_check contact)
ARK_DEATH_LATE = 2
ARK_TURN_SCRIPT = $F25300       ; slot 83 of the second script region (tools/ark_poses.py turn_script)
ARK_FIND_MUSIC = $78            ; script command $33 music of the item fanfare (everscript FANFARE_ITEM)
; slot 82 of the second script region ("arms over the head", catalog 0/30), kept, not used for finds
ARK_FIND_SCRIPT = $F25200
; the finds show the victory pose (wind-up, then the fist, catalog 2/32). ARK_FIND_ALL is a switch for measuring
; builds: 0 = off (the released game); 1 = every item fanfare ($33 $78) starts the find pose on Ark, also where SoE's
; script has no RAISE
ARK_FIND_ALL = 0
ARK_FIND_ALL_POSE = 3           ; 1: V1 the fist; 2: V2 Terranigma's holding up from the front (0/3); 3: V2b in Ark's facing
ARK_FIND_N_SCRIPT = $F27100     ; slot 113 of the second script region: the V2b find pose facing N (catalog 0/4)
ARK_FIND_E_SCRIPT = $F27200     ; slot 114: the V2b find pose facing E/W (catalog 0/5)
if ARK_FIND_ALL != 0
ARK_FIND_POSE_SCRIPT = ARK_FIND_SCRIPT; with the switch: a RAISE after the item fanfare sets or keeps the measured pose
else
ARK_FIND_POSE_SCRIPT = ARK_VICTORY_SCRIPT
endif
; the boss fanfare ($33 $36) before Rimsala's Diamond Eye: a find (traced on soe_boss_rimsala: the music command at
; this script address, then RAISE $3EA6)
ARK_FIND_RIMSALA = $95AB45
ARK_FIND_TINY = $95A3CF         ; the same for Tiny's Diamond Eyes (address from a scan of the ROM)

; plausibility of a save slot with a right checksum before the load menu prints it (SoE's slot layout, unchanged;
; nothing is written)
ARK_SAVE_SLOTS = 4              ; slots at $30:6002 + n*$331 ($C4:599A)
ARK_SAVE_LOCATION = $02         ; location name, ASCII, 0-terminated (printed by the load menu, $8D:CC35)
ARK_SAVE_NAME = $26             ; boy's name, ASCII, 0-terminated
ARK_SAVE_TEXT_LEN = $24         ; bytes of each text field
ARK_SAVE_LEVEL = $9D            ; boy's level
ARK_SAVE_LEVEL_MAX = 99

; (src/crash.asm): the crash screen for BRK and COP
ARK_CRASH_SCREEN = 1            ; 1: the native COP and BRK vectors show the crash screen; 0: SoE's STP
ARK_CRASH_STACK = $1FFF         ; the handler's stack (WRAM bank 0; the old S may point anywhere)
; the blue of the Windows 10/11 bluescreen #0078D7, each channel rounded to the nearest SNES level (c5 ->
; c5<<3|c5>>2): R 0, G 15 (#7B), B 26 (#D6) = #007BD6
ARK_CRASH_BG = $69E0            ; background colour (BGR555): bluescreen blue (was $0010, dark red)
; the version line's light colour (colour 14) on the crash screen: white, as the font; the title's light grey
; (#BDBDBD) has only 2.33:1 on the blue, white 4.37:1 (colour 13, the dark shade, stays the title's)
ARK_CRASH_VERSION_FG = $7FFF
ARK_CRASH_GLYPHS = 26           ; glyphs of the crash font (0-9, A-F, G H K M O P R S U X); tile n+1 = glyph n, tile 0 blank
ARK_CRASH_KIND_SPC = 3          ; the kind shown as "CRASH SPC" (a wait for the sound chip timed out; BRK = $00, COP = $02)
; watchdog on SoE's nine waits for the sound chip (src/spcwait.asm)
ARK_SPC_WATCHDOG = 1            ; 1: the waits give up after ARK_SPC_TIMEOUT and show "CRASH SPC"; 0: SoE's endless waits
; EDL = 0 at power-on (src/spcboot.asm, Snes9x 1.60 without sound)
; 1: the first upload starts a stub that sets EDL = 0, then SoE's loader; 0: SoE's start unchanged
ARK_SPC_BOOT_EDL = 1
; region spc_code3: the tail of SoE's first upload block (ARAM $0788-$07D3) and its closing header
ARK_SPC_BOOT_ROM = $81808C
ARK_SPC_BOOT_SIZE = $50         ; up to the closing header's start address ($81:80DA-$80DB)
ARK_SPC_BOOT_ARAM = $0788       ; where the stub lands in the sound RAM
ARK_SPC_BOOT_STUB_LEN = 9
ARK_SPCWAIT = $F28000           ; code region 3: SoE's upload routines rebuilt with the chains ($F2:8000-$F2:FFFF)
ARK_SPCWAIT_SIZE = $8000
; the timeout (2 s); the counts below are derived from it in master clocks (21 477 273 per s)
ARK_SPC_TIMEOUT_MS = 2000
ARK_SPC_CHAIN = 64              ; exact copies per wait (normal play: at most 22 reads)
ARK_SPC_CHAIN_8087 = 1024       ; $8C:8087 (normal 782-68 145 reads): copies before each 48-clock counter step
ARK_SPC_8087_COUNT = 873        ; counter steps at $8087: 873 * (1024 + 1) * 48 master clocks = 2.000 s
ARK_SPC_81C6_AFTER = 7          ; $81C6 copies behind the loop head of $819E and in front of it (BNE reach 128 bytes):
ARK_SPC_81C6_BEFORE = 9         ; 16 copies (normal 1-13 reads)
; 6 bytes: the counter of the plain loops behind the chains, +4 the compare mask of the old loops (free:
; $7F:FE64-$7F:FE6F)
ARK_SPC_CTR = $7FFE64
; SoE's old loops (wild jumps): 54 075 + 65 536 * 2 = 185 147 rounds of 232 master clocks = 2 s
ARK_SPC_DEAD_L = 54075
ARK_SPC_DEAD_H = 3
ARK_SPC_SLOW8_L = 233           ; A 8 bit: 233 + 256 * (141 + 256 * 6) = 429 545 rounds of 100 master clocks = 2 s
ARK_SPC_SLOW8_M = 142
ARK_SPC_SLOW8_H = 7
ARK_SPC_SLOW16_L = 24406        ; A 16 bit: 24 406 + 65 536 * 5 = 352 086 rounds of 122 master clocks = 2 s
ARK_SPC_SLOW16_H = 6
ARK_CRASH_VTILE = 32            ; first tile of the version line (ARK_LOGO_VERSION_TILES * 4 tiles of 8x8)
ARK_CRASH_COL = 4               ; left column of the texts (8x8 tiles)
ARK_CRASH_VAL = 5               ; column of the values behind their names
ARK_CRASH_ROW_TITLE = 5         ; "CRASH BRK" / "CRASH COP"
ARK_CRASH_ROW_VERSION = 7       ; the version line (two rows of 8x8 tiles)
ARK_CRASH_ROW_MAP = 11
ARK_CRASH_ROW_PC = 12
ARK_CRASH_ROW_MUS = 13
ARK_CRASH_ROW_SFX = 14
ARK_CRASH_ROW_GRP = 15
