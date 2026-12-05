@echo off
cd /d "%~dp0"
for /L %%s in (2,1,10) do py timing_laptop.py --seed %%s
for /L %%s in (1,1,10) do py timing_laptop.py --sizes 100 --seed %%s
echo === TODO TERMINADO ===
pause