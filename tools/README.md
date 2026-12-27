# What the files in this folder do

These are the rules of the builder. There are many files because each one has a single job, and `build.py` calls them one after the other. About two thirds of the code is about music: the pieces are arranged anew from the notes in your Terranigma file, for the instruments of Secret of Evermore.

Short names used here: "SoE" is Secret of Evermore. "The boy" is SoE's original hero, whose place Ark takes. File names starting with `m6_` come from the working title of the music part.

## Start

| File | What it does |
|---|---|
| `build.py` | The starting point: checks both ROM files, applies the patch, calls all the other rules and writes the finished game. |
| `builder_manifest.json` | The list of every place in the game that the builder is allowed to fill, so that nothing else gets overwritten by accident. |

## Ark

| File | What it does |
|---|---|
| `ark_convert.py` | Converts Ark's images from Terranigma's sprite format into SoE's. |
| `ark_motion.py` | Makes the animations for walking, running and skidding. |
| `ark_combat.py` | Shows Ark instead of the boy when attacking, dodging, getting hit and casting spells. |
| `ark_poses.py` | Shows Ark instead of the boy in story scenes, for example when he picks something up, falls or sleeps. |
| `ark_dust.py` | Adds the small dust clouds from Terranigma when Ark skids to a stop. |
| `ark_spear.py` | Gives the spear its own colour for each weapon. |
| `ark_weapons.py` | Defines which SoE weapon appears as which Terranigma spear, with its name and attack value (the result is already in the patch). |
| `ark_area_palettes.py` | Makes sure that Ark keeps his normal colours in areas where SoE changes the boy's colours. |
| `ark_clone_palette.py` | Computes the colours of Ark's evil double in the boss fight against the shapeshifters. |
| `ark_clone_attack.py` | Teaches this double two of Ark's own attacks. |
| `hud_portrait.py` | Puts Ark's head into the status display at the bottom of the screen. |

## Music and sound

| File | What it does |
|---|---|
| `area_music.py` | Holds the recipes for the music of most places and says where each piece is played. |
| `ivor_music.py` | Holds the recipe for the music of Ivor Tower. |
| `thraxx_music.py` | Holds the recipe for the music of the boss fight against Thraxx. |
| `music_recipe.py` | Reads such a recipe (which voice plays on which instrument, how loud, on which side) and turns it into a finished piece. |
| `music_sections.py` | Lets a piece switch between SoE's own melody and one from Terranigma, used for Horace's camp. |
| `music_courses.py` | Adds changes within a single note, such as vibrato, trills and getting louder or quieter. |
| `m6_boss.py` | The arranger: lays the notes of a Terranigma piece out on tracks for SoE's instruments. |
| `m6_mashup.py` | Weaves Terranigma melodies into SoE's music and puts the new tracks into the game. |
| `m6_common.py` | Works out how high each SoE instrument really sounds, so that the melodies are in tune. |
| `tn_music.py` | Reads the notes, instruments and tempo of a piece from your Terranigma file. |
| `soe_music.py` | Reads music and instruments from your SoE file and knows the format of its sound driver. |
| `soe_score.py` | Translates SoE's music data into readable text and back. |
| `soe_live.py` | Finds out which music data the game never uses, to make room in the very small sound memory. |
| `tn_sfx.py` | Takes the sounds of Ark's moves, such as jump and stab, from your Terranigma file and adds them to the game. |
| `fx_guard.py` | Makes a table that keeps the game from playing sound effects that are no longer in memory, because that could freeze it. |

## Reading Terranigma

| File | What it does |
|---|---|
| `tn_extract.py` | Reads Ark's images and colours from your Terranigma file. |
| `tn_lz.py` | Unpacks compressed graphics from your Terranigma file. |
| `tn_icons.py` | Takes the weapon symbols for the menu from your Terranigma file and fits them to SoE's colours. |
| `tn_versions.json` | The addresses where Ark's images are in the Terranigma file, and how long each image is shown. |

## Reading and changing Secret of Evermore

| File | What it does |
|---|---|
| `soe_boy_anims.py` | Finds the boy's animations and images in your SoE file, so that Ark can take their place. |
| `soe_logo.py` | Turns the title screen into "Secret of Terramore" and adds the version number. |
| `soe_title.py` | Changes the film title on the cinema at the beginning of the game. |
| `soe_text.py` | Reads and writes SoE's compressed dialogue texts; it was used to change the weapon names in them (the result is already in the patch). |

## Helpers

| File | What it does |
|---|---|
| `bps.py` | Applies a patch file in the BPS format. |
| `pngio.py` | Reads and writes PNG pictures, only used for comparison pictures during development. |
