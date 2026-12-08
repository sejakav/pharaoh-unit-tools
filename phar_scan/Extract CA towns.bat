@echo off
rem Copies CA's compiled small towns out of the game packs into out\extracted (about 1.3 GB):
rem every file of the Hittite town whose source is in the Assembly Kit (to check the reader against its source),
rem and for every small town, Pharaoh's and Troy's: its pieces (bmd_data.bin and each battle's own layer),
rem its hand-placed and grown plants (tree_list.bin), its heights (hf_height_map.data) and its battle logic
rem (prefabs/<town>_minor_logic.bmd: the AI streets), its ground textures (blend0.dds and blend1.dds: the weights of
rem its 8 textures) and the names of those 8 textures (terrain/tiles/battle/_tile_database/tiles/<town>.xml).
cd /d "%~dp0"
py extract_files.py "terrain/tiles/battle/phar_minor_settlement/phar_anatolian_hit_low_360_01_14x10/*" "terrain/tiles/battle/*minor_settlement*/*/*bmd_data.bin" "terrain/tiles/battle/*minor_settlement*/*/*.tree_list.bin" "terrain/tiles/battle/*minor_settlement*/*/hf_height_map.data" "prefabs/*_minor_logic*.bmd" "terrain/tiles/battle/*minor_settlement*/*/blend?.dds" "terrain/tiles/battle/_tile_database/tiles/*minor_settlement*.xml" > out\extract_ca_towns.log
echo Done. The list of files is in out\extract_ca_towns.log
pause
