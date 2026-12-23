# Para y elimina los contenedores del laboratorio. Los datos de data/ se conservan.
. "$PSScriptRoot\_common.ps1"
docker compose --profile gui --profile tools down
exit $LASTEXITCODE
