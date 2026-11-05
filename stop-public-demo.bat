@echo off
cd /d "%~dp0"
echo Stopping the tunnel and the app (data is kept in the neo4j_data volume)...
docker compose --profile cloudflare --profile tunnel stop
echo Done.
pause
