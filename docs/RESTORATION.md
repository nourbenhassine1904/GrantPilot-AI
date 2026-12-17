## Restauration du poste de démonstration

Le dépôt contient le code, les tests, les questions, les résultats publiés et les supports. Le dossier privé de sauvegarde créé le 17 décembre contient les fichiers suivants.

| Fichier hors Git | Rôle |
|---|---|
| `GrantPilot-AI.bundle` | Historique de la branche et code suivi par Git |
| `Donnees-locales.zip` | `data/raw` (trois PDF), `data/processed/catalog.db`, poids MiniLM et tokenizer de contrôle sous `.cache`, site `frontend/dist` |
| `grantpilot_minilm_final_v1.snapshot` | Instantané natif de la collection finale, vérifié par SHA-256 |
| `GrantPilot-Equipe.zip` | Copie partageable de `deliverables` uniquement |
| `SHA256SUMS.txt` | Empreintes des quatre fichiers |

Sur une **nouvelle machine**, installer Git, Python 3.12 et Docker Desktop en mode Linux. Le build fourni permet de servir React sans Node. Pour le reconstruire, utiliser Node 22.12 et les commandes npm du README. Le venv, les modules npm, les identifiants, les journaux privés et le volume Docker actif sont exclus. Les dépendances Python et l’image Docker nécessitent un accès réseau si elles sont absentes.

Depuis le dossier des sauvegardes dans PowerShell, choisir un emplacement neuf. Ne jamais décompresser sur le poste de démonstration actif.

```powershell
$backup = (Get-Location).Path
Get-Content .\SHA256SUMS.txt | ForEach-Object {
    $hash,$name = $_ -split '  ',2
    if ((Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash -ne $hash) { throw "Archive incorrecte $name" }
}
$dest = 'C:\GrantPilot-Restauration'
if (Test-Path $dest) { throw 'Choisir un dossier neuf' }
git clone --branch final-validation .\GrantPilot-AI.bundle $dest
if ($LASTEXITCODE) { throw 'Clone interrompu' }
Expand-Archive -LiteralPath .\Donnees-locales.zip -DestinationPath $dest
Set-Location $dest
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
docker compose up -d qdrant
```

Attendre que Qdrant 1.20.0 soit prêt. Sur l’instance locale neuve uniquement, restaurer le snapshot avec [la procédure Qdrant](https://qdrant.tech/documentation/snapshots/) et curl.exe. Le contrôle d’existence protège une collection déjà présente.

```powershell
$base = 'http://127.0.0.1:6333/collections/grantpilot_minilm_final_v1'
$exists = Invoke-RestMethod "$base/exists" -ErrorAction Stop
if ($exists.result.exists) { throw 'Collection présente, ne pas remplacer' }
$snapshot = Join-Path $backup 'grantpilot_minilm_final_v1.snapshot'
curl.exe --fail --show-error -X POST "$base/snapshots/upload?priority=snapshot&wait=true" -F "snapshot=@$snapshot"
if ($LASTEXITCODE) { throw 'Restauration interrompue' }
$env:HF_HOME = (Resolve-Path .cache/huggingface).Path
$env:HF_HUB_OFFLINE = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:QDRANT_COLLECTION = 'grantpilot_minilm_final_v1'
$env:QDRANT_URL = 'http://127.0.0.1:6333'
.\.venv\Scripts\python.exe eval/verify_corpus.py
if ($LASTEXITCODE) { throw 'Corpus à contrôler' }
powershell.exe -NoProfile -File .\deliverables\Start-GrantPilot.ps1 -Port 18210
```

Le mode hors ligne fonctionne sans fichier `.env`. Pour un usage Live autorisé, créer séparément un fichier local depuis `.env.example` et y renseigner la clé en privé. Ne jamais la joindre aux archives. Le clone issu du bundle a un dépôt distant local. L’URL GitHub de référence est indiquée dans le README et dans la [branche de livraison](https://github.com/nourbenhassine1904/GrantPilot-AI/tree/final-validation).

Le contrôle de livraison vérifie les empreintes et l’intégrité des archives. La restauration sur une seconde instance reste à tester. Ne pas exécuter cette procédure sur la collection finale.
