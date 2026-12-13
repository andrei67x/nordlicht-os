# GitHub setup for Nordlicht OS updates

One-time setup, about 10 minutes. Afterwards every push to `main` that touches
`paket/` or `VERSION` publishes an update that all sticks (Nordlicht OS 0.6.0+) pick up.

```
you push ──▶ GitHub Actions builds nordlicht-desktop_0.6.0-N_all.deb
           ──▶ signs the apt repository with your key
           ──▶ publishes it on https://andrei67x.github.io/nordlicht-os/apt
                                   ▲
sticks: "Nordlicht aktualisieren" ─┘ (apt checks the signature)
```

You need:
- the repo ZIP (`nordlicht-os-repo-0.6.0.zip`)
- the private key file `NORDLICHT-PRIVATER-SCHLUESSEL-geheim.asc` in your Downloads
  (created on your Mac, it never left it)

---

## 1. Create the empty repository

1. Open **https://github.com/new**
2. Owner **andrei67x**, Repository name **`nordlicht-os`** (exactly this, the update address depends on it)
3. **Public** (GitHub Pages is free for public repos; the private key is *not* in the repo)
4. Leave **everything unticked**: no README, no .gitignore, no license
5. If the form offers an **object format / hash algorithm**, keep **SHA-1**.
   SHA-256 repos are still a preview on GitHub, and Pages deployments fail with them.
6. **Create repository**

## 2. Add the signing key as a secret

1. In the new repo: **Settings → Secrets and variables → Actions → New repository secret**
2. Name: **`NORDLICHT_GPG_KEY`**
3. Secret: open `NORDLICHT-PRIVATER-SCHLUESSEL-geheim.asc` with TextEdit
   (right-click → Open With → TextEdit), select all (⌘A), copy (⌘C), paste here.
   It must start with `-----BEGIN PGP PRIVATE KEY BLOCK-----` and end with `-----END PGP PRIVATE KEY BLOCK-----`.
4. **Add secret**

## 3. Switch on GitHub Pages

1. **Settings → Pages**
2. *Build and deployment → Source*: **GitHub Actions**

That's all, no branch needs to be picked.

## 4. Upload the code

A drag-and-drop upload on the website doesn't work well here: the kit has ~130 files
(GitHub's web upload takes 100 at a time) and Finder hides the `.github` folder that holds the workflows.
Use one of these two instead:

### Option A – Terminal (git is already on your Mac)

```bash
cd ~/Downloads
unzip nordlicht-os-repo-0.6.0.zip        # creates the folder nordlicht-os
cd nordlicht-os
git init -b main
git add .
git commit -m "Nordlicht OS 0.6.0"
git remote add origin https://github.com/andrei67x/nordlicht-os.git
git push -u origin main
```

On the first push Git asks for your login. GitHub doesn't accept your normal password there:
- either install the GitHub CLI once (`brew install gh` or `sudo port install gh`) and run `gh auth login`,
- or create a token at **https://github.com/settings/tokens** (*classic*, scope **repo** + **workflow**)
  and paste it as the password.
- If the push is rejected with *“…without `workflow` scope”*: run `gh auth refresh -s workflow`
  (or give the token the **workflow** scope) and push again.

### Option B – GitHub Desktop (no terminal)

1. Install **https://desktop.github.com** and sign in with your GitHub account
2. *File → Clone Repository…* → **andrei67x/nordlicht-os** (the empty repo from step 1) → choose a folder → *Clone*
3. Unzip `nordlicht-os-repo-0.6.0.zip` and copy **the contents** of its `nordlicht-os` folder into the cloned folder.
   In Finder press **⌘⇧.** first so the hidden `.github` and `.gitignore` are visible and get copied too
4. Back in GitHub Desktop: summary “Nordlicht OS 0.6.0” → **Commit to main** → **Push origin**

## 5. Check that it worked

1. Repo → **Actions**: “Nordlicht-Paket & Updates veröffentlichen” should turn green (≈ 3 min)
2. Open **https://andrei67x.github.io/nordlicht-os/**. It shows “Nordlicht OS – Paketquelle” and the current version
3. Fingerprint on that page: `90DE8909423E226BC9E80654B003C93D6ABE0337`

If the run is red, open it. The most common causes:
- *Secret NORDLICHT_GPG_KEY fehlt* → step 2
- *Privater Schlüssel … nicht gefunden* → the secret holds a different key or was pasted incompletely
- *deploy-pages … Pages not enabled* → step 3, then *Re-run all jobs*

## 6. Put the private key away

The private key is the only thing that can publish updates to your sticks.
- Store `NORDLICHT-PRIVATER-SCHLUESSEL-geheim.asc` somewhere safe (password manager / encrypted backup).
- Then delete it from Downloads and empty the Trash.
- **Never** commit it. `.gitignore` blocks the file name, as a safety net.

If you lose it, updates still work as long as the GitHub secret exists. Only for a *new* key
would every stick need the new public key (via a new ISO).

---

## Day to day

| You want to … | Do this |
|---|---|
| ship a change to Looks/Widgets/Kontor… | edit under `paket/nordlicht-desktop/`, commit, push → sticks get it via **Nordlicht aktualisieren** |
| re-publish without changes | Actions → “Nordlicht-Paket & Updates veröffentlichen” → **Run workflow** |
| build a new ISO in the cloud | Actions → “Nordlicht OS bauen” → **Run workflow** (ISO as artifact, ~40 min) |
| publish an ISO as a release | `git tag v0.6.0 && git push --tags` → Releases page gets the ISO |
| change the base (packages, kernel, boot) | edit `config/…` → needs a new ISO |

Package versions are `VERSION-<run number>` (e.g. `0.6.0-12`), so every run is automatically newer.
An ISO you build yourself contains `0.6.0-0` and therefore always takes the GitHub version as an update.
