@echo off
cd /d "%~dp0"
py extract_files.py terrain/battles/phar_combi/battle_locations_map.xml terrain/battles/phar_combi/battle_locations_map.bin terrain/battles/phar_combi/blm_catchment_override_map.dds terrain/battles/phar_combi/blm_primary_mask.dds terrain/battles/phar_combi/blm_secondary_mask.dds terrain/campaigns/phar_combi/settlement_rotation_override.xml
pause
