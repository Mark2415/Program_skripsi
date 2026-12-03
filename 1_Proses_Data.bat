@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || goto :gagal
)
set "PY=%~dp0.venv\Scripts\python.exe"
rem pasang pustaka bila ada yang belum terpasang (juga bila pemasangan sebelumnya terputus)
"%PY%" -c "import pandas,numpy,scipy,sklearn,statsmodels,xgboost,joblib,matplotlib,seaborn,tqdm,requests,icalendar,pyarrow,nbconvert,ipykernel,streamlit,plotly" >nul 2>nul
if errorlevel 1 (
  echo Memasang pustaka, butuh internet ...
  "%PY%" -m pip install -r requirements.txt || goto :gagal
)
"%PY%" -m nbconvert --to notebook --execute notebook\01_ETL.ipynb --stdout --ExecutePreprocessor.timeout=-1 > nul || goto :gagal
"%PY%" -m nbconvert --to notebook --execute notebook\02_EDA.ipynb --stdout --ExecutePreprocessor.timeout=-1 > nul || goto :gagal
"%PY%" -m nbconvert --to notebook --execute notebook\03_Analisis.ipynb --stdout --ExecutePreprocessor.timeout=-1 > nul || goto :gagal
pause
exit /b 0
:gagal
echo [GAGAL] Lihat pesan di atas.
pause
exit /b 1
