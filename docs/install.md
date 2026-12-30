# Installing Gideon Transcribe

This guide is for the IT generalist who will install and look after the app. It does not assume you are a programmer, and it does not ask you to choose between ways of doing anything: each step is one command, or one thing to click, followed by how to check it worked.

The app runs on one server in your office, on Docker, and nothing it does leaves the building. Installing it is about two hours the first time, most of it waiting for downloads. Once it is running, keeping it running is one script, `./transcribe`, and one command to upgrade.

**Nothing is ever pushed from a workstation to the server, and nothing is ever copied over the install folder.** Code reaches the server only by `./transcribe upgrade <tag>`, which fetches a Release from GitHub and checks it out. If you find yourself copying files onto the server by hand, stop: that is not how this app is installed or changed.

## Start here: the quickest install

The shortest way from a fresh server to the app in a browser: the server alone, no graphics card, a certificate the install makes for you, and one Local admin to sign in with. Allow about thirty minutes once Ubuntu is prepared, most of it downloads. Nothing done here is undone later: sign-in with office accounts, your own certificate, a graphics card, the AI assistant, a backup and mail are each added afterwards with one command.

**You need** a server running Ubuntu Server 24.04 or newer, a data drive separate from the operating system's, an account on it that can use `sudo`, and a name for the app that your office's DNS will answer (it can be made after the install). The server must be able to reach the hosts in the appendix while it installs.

**Do this**, in order:

1. **Prepare Ubuntu:** [Step 0](#step-0-prepare-ubuntu). Without a graphics card that is Docker and the image store's place; the two NVIDIA parts wait until there is a card.
2. **Make the app's account and its two folders:** [Step 1](#step-1-prepare-the-server), three commands. On a server whose data drive is at `/data`, the usual folders are `/data/transcribe` and `/opt/gideon-transcribe`.
3. **Fetch a Release:** [Step 2](#step-2-clone-a-release), one command.

    (Steps 1 to 3 can also be done by one script, `prepare.sh`, which asks before each change. It is new and **not yet proven on a clean server**, so the three steps by hand remain the way this guide stands behind; [the prepare step](#the-prepare-step-new-and-not-yet-proven) says what it does.)
4. **Run the install** from the install home:

    ```bash
    ./transcribe install
    ```

    It checks what the server has, then asks one thing: **the address people will use**. Type the app's name, for example `transcribe.example.internal`. Then it shows one screen of everything else, already filled in. Read it, and press Enter.

    | Line on the screen | What it proposes | Change it when |
    |---|---|---|
    | The address, The port | The name you typed, and 8443 | Another port is wanted |
    | Listens on | The server's own LAN address | The server has several and this is the wrong one |
    | Who may connect | The server's own network | People on other office networks must reach the app: give every network, separated by spaces |
    | The data folder | The folder you made in step 2 | It is not the one you meant |
    | The time zone | The server's own | The office's differs |
    | The certificate | A self-signed one, made now | Your own is ready: put it in `tls/` first (Step 3) |
    | Sign-in | Local admins only | The directory checklist is done and you have its answers to hand |
    | Transcription, The AI assistant, The fast lane | What the server's card allows; without a card, not installed | You want to decide yourself |
    | Backup, Mail | None | You have the store's or the relay's details to hand |

    A number changes that line. A fact (the first six) is asked there and then. A piece (the certificate and below) is marked "asked when you go on", and its questions follow once you press Enter. Then it asks **Do the rest now?**: Enter, for yes. (To see what the server has before answering anything, `./transcribe preflight` prints the install's opening checks on their own and changes nothing.)

5. **Give the Local admin a long password** when it asks, and keep it where the office keeps such things. Then it runs its checks; without a card they end with notes, not failures.
6. **Open the address it prints** in a browser on an office computer and sign in as the Local admin. The browser warns about the certificate until that computer trusts it once; `./transcribe tls self-signed` prints how.

**What you have now:** cases, incidents, notes, clips, documents and sharing, all working. A recording somebody uploads is kept and waits for a graphics card.

**Add the rest when you are ready**, each with one command on the server:

| When | The command | Read first |
|---|---|---|
| People should sign in with their office accounts | `./transcribe add directory` | The directory checklist, section 2 |
| The office's own certificate is ready | Step 3, then `docker compose restart caddy` | The certificate request, section 2 |
| A graphics card is in the server | `./transcribe add transcription` | Step 0's two NVIDIA parts; the ladder, section 1 |
| The card has room, or the office runs an engine on the LAN | `./transcribe add engine` | The Local engine, section 3 |
| Recordings made in the app should not wait behind a long job | `./transcribe add fast-lane` | The fast lane, section 3 |
| There is somewhere off the server to keep a nightly copy | `./transcribe add backup` | The backup, section 3 |
| The app should send mail | `./transcribe add mail` | The mail, section 3 |
| A case's Map tab should show streets under the cameras' paths | `./transcribe basemap fetch` | The street map, section 3 |

`./transcribe pieces` lists what is on, off and not installed at any time.

**In this guide**

| Section | What it is for |
|---|---|
| [1. What you need](#1-what-you-need-by-what-the-server-has) | What a graphics card opens, by its memory, and what the server itself needs. Read it before buying. |
| [2. Before you start](#2-before-you-start) | Two preparations done away from the server, both optional: the directory and your own certificate. |
| [3. Install](#3-install) | Every step in full, then each piece that can be added later. |
| [4. Check](#4-check) | What each line of `./transcribe check` means. |
| [5. First sign-in](#5-first-sign-in) | The first recording, once round. |
| [6. When it fails](#6-when-it-fails) | Each message, what it means and the fix. |
| [7. Upgrade](#7-upgrade), [8. Roll back](#8-roll-back), [9. Uninstall](#9-uninstall) | Keeping it running. |
| [10. Appendix](#10-appendix) | Every environment key, the files beside them, and the hosts the server must reach. |

## 1. What you need, by what the server has

The app is installed in pieces. The server alone runs the app; each piece is added when the office has what it needs, at install or later with one command. Nothing has to wait for everything: an office whose graphics card is still on order installs today and adds transcription when the card arrives.

**One number decides most of it: the graphics card's memory.** This is the ladder. `./transcribe install` prints it with your server's own row marked, `./transcribe pieces` prints your row, and the Panel's Installation page shows it as a bar.

| What the server has | What it opens | Card memory | What else it needs |
|---|---|---|---|
| **The server alone** | Cases, incidents, chronology, notes, clips, documents, sharing, the Panel. Recordings people upload are kept and wait for a card. | none | Ubuntu Server 24.04 or newer; Docker with the Compose plugin; a data drive; a name in your DNS; a certificate (the install makes a self-signed one). About 6 GB of images to fetch, once. |
| **+ a small card** | Transcription, translation to English, speakers told apart, the Speakers page; short recordings. | 16 to 23 GB | The NVIDIA driver (570 or newer) and the container toolkit with CDI. Batch size 4; a recording over an hour may run out of memory. About 12 GB of models to fetch, once. |
| **+ a card** | The same, for recordings up to about two hours. | 24 to 31 GB | Batch size 8. |
| **+ a larger card** | The same, at the measured speed. | 32 GB and up | Batch size 16. |
| **+ room for the engine** | The AI assistant: summaries, chats, translation to English, proposed events, the incident memo and its facts sheet, the comparison, and vision (the Local engine's model reads pictures). | 72 GB and up, or a second card of 48 GB | The Local engine is the office's own model (Qwen3.8-27B, 31 GB, fetched once). Beside transcription it takes all the card has left, 48 GB at least; a second card holds it alone. **Or** an engine your office already runs on the LAN, which needs no card here at all. |
| **+ the fast lane** | A recording made in the app transcribed without waiting behind a long job. | + 8 GB | 32 GB with transcription alone; 80 GB with the engine on the same card too. |
| **The measured setup** | Everything at once, as the office that wrote the app runs it. | 96 GB | One card; the only configuration measured end to end. |

![What a card opens, by its memory](install-ladder.svg)

Any NVIDIA card of compute capability 7.5 or newer under a driver of 570 or newer is expected to run the stack; the self-test says whether yours has been verified, and `docs/research/graphics-cards.md` keeps what is verified, what is expected, example cards for each row, and what offices report. The memory figures come from measuring the service on six hours of real recordings and adding room (the service's own README, "GPU budget"): the transcription service holds 20 GB, the diarizer about 4 GB and about 2.5 GB more for every hour of a recording past the first, the Local engine about 20 GB, the fast lane about 8 GB. Every figure is an estimate until an office measures its card.

The other pieces need no hardware: **the office directory** (sign-in with office accounts and groups; without it, Local admins only), **a mail relay** (notifications, the retention digest, the Operator mail) and **a backup store** (nightly encrypted Snapshots off the box and a monthly restore drill; an SFTP account on an office file store).

**The quickest install**, to see it work, is the page this guide opens with ("Start here"): the server alone, a self-signed certificate, Local admins only, one recording through to "Waiting for the card". Every other piece is added later with one command, and nothing done for the quick install is undone.

**The server itself** needs:

- **Ubuntu Server 24.04 or newer.** Step 0 below prepares it: Docker, and with a card the driver and the container toolkit.
- **Docker with the Compose plugin.** `docker compose version` prints a version when it is right. The app needs Compose as a plugin (`docker compose`, with a space), not the older separate `docker-compose`.
- **Memory, cores and disk.** The app itself is light on the host: about 4 cores and 16 GB of memory serve the app, its workers, the web server and the database on a server with no card, and the diarizer beside the transcription service wants about 4 GB more. More cores make media work faster (the appendix's two media keys are how you share them); the card does the rest. These are the app's own estimates, not a measured floor, and the server the office that wrote the app runs is a much larger machine shared with other work, so it says nothing about the least that serves. Docker's disk (the root disk, unless Step 0 moved Docker's data root to a volume of its own) holds the images, two tags of each, and this project's build cache, kept between upgrades up to `BUILD_CACHE_GB` (60 GB as shipped) so that an upgrade rebuilds only what changed: keep 100 GB free there, and the upgrade refuses to build an image with under 40 GB.
- **A data drive**, separate from the drive the operating system is on, and large. Recordings are big: a six-hour body-worn camera export is about 13 GB. The app keeps 200 GB free on this drive by default and pauses uploads when it cannot.
- **An account on the server with `sudo` and in the `docker` group**, for the person installing. This guide calls it the compose admin. It is a separate thing from the `transcribe` account the app runs as, which is made in the server preparation step and is never in the docker group.
- **For the transcription piece**, now or later: the NVIDIA driver and the NVIDIA container toolkit with CDI turned on, so Docker can hand the card to a container. Step 0 has the commands; `./transcribe install` checks both.

**A name and a certificate.** The app answers on one hostname in your office's DNS, over HTTPS. The certificate comes from your office's own certificate authority (section 2 has the request), or the install makes a self-signed one now and the office's own replaces it later.

**Access to the office directory**, if sign-in is to be against Active Directory. Section 2 has the checklist; an office without it runs with Local admins and adds the directory later.

**Network access from the server**, at install and upgrade time, to the hosts in the appendix: GitHub for the code, the container registries for the images, Hugging Face for the models. At run time the server talks only to your domain controllers and to itself.

## 2. Before you start

**Everything in this section is optional.** Two things are done away from the server, and each needs somebody with the right permissions. Do the ones your office wants first, so the install itself is not held up. None of them is required to install: without the directory the app runs with Local admins (`./transcribe add directory` later), without a certificate from the office the install makes a self-signed one (below).

### The directory checklist (optional)

You are making two groups, one read-only account, and one file. Do it by clicking, or with PowerShell; both come to the same thing.

1. **Create the Sign-in group.** Everybody in it may sign in to the app. Nested groups count, so it can hold other groups.
2. **Create an Admin group** if you want Admins to come from the directory. Everybody in it is an Admin of the app. This is optional; an Admin can also be set by hand in the app, and there is always a Local admin.
3. **Create the bind account.** A read-only directory account the app signs in as to look people up. An ordinary domain account is enough: it needs no delegation, no group beyond Domain Users, and no right to see `memberOf`, because the app reads the groups' member lists instead. Set its password never to expire, and write the password down somewhere safe; you will type it once, into `./transcribe install`, and it goes into a file only the app reads.
4. **Export the office CA root as PEM.** The app checks your domain controllers' certificates against it. Take it from any PEM your office already trusts, or export it from any domain-joined machine (see below).
5. The eight `LDAP_*` keys in the appendix are what `./transcribe install` asks you for. Have the group names, the bind account's logon name, and your domain's base DN to hand.
6. When the app is running, **Test directory connection** on its Status page proves the whole chain.

**By clicking**, in Active Directory Users and Computers: New, Group, for each group; New, User, for the bind account, with "Password never expires" ticked and "User cannot change password" ticked; add the first users to the Sign-in group.

**By PowerShell**, on any workstation with the directory tools, run as an account allowed to create objects. Replace the angle-bracket parts, and name one domain controller in `-Server`:

```powershell
New-ADGroup -Name "<Sign-in group>" -GroupScope Global -Path "<OU distinguished name>" -Server <a domain controller> -Credential (Get-Credential)
$password = Read-Host -AsSecureString "Password for the bind account"
New-ADUser -Name "<bind account>" -SamAccountName "<bind account>" -UserPrincipalName "<bind account>@<your domain>" -AccountPassword $password -Enabled $true -PasswordNeverExpires $true -CannotChangePassword $true -ChangePasswordAtLogon $false -Path "<OU distinguished name>" -Server <a domain controller> -Credential (Get-Credential)
Add-ADGroupMember -Identity "<Sign-in group>" -Members <a first user> -Server <a domain controller> -Credential (Get-Credential)
```

Repeat the first line for an Admin group if you want one.

**The CA root as PEM**, from any domain-joined Windows machine:

```powershell
Export-Certificate -Cert (Get-ChildItem Cert:\LocalMachine\Root | Where-Object Subject -like "*<your CA's name>*") -FilePath office-root.cer
certutil -encode office-root.cer office-root.pem
```

Three warnings:

- **Give the other domain controllers a minute** after creating the objects before you test anything. Replication is not instant.
- **Never test the bind with a wrong password against the real account.** A domain lockout policy can lock it after a few wrong tries, for a period, and then nobody can sign in to the app.
- **A blank password may be accepted as an anonymous bind**, so a test that "passes" with an empty password proves nothing. Test with the real one.

### The certificate request (or a self-signed one)

The app's certificate comes from your office CA, on the Web Server template, for the app's hostname. The key is made on the server and never leaves it.

**No certificate authority?** Answer `self-signed` when `./transcribe install` asks about the certificate, and it makes one: a root (`tls/self-signed-root.pem`, ten years) that every workstation trusts once, and a certificate for the app's name signed by it (two years). It prints the trust step for Windows (`certutil -addstore -f Root self-signed-root.pem` as an administrator, or Group Policy's Trusted Root Certification Authorities) and for a Mac. `./transcribe tls self-signed` renews it under the same root, so the workstations need nothing again. The office's own certificate replaces it later: put its `cert.pem` and `key.pem` in `tls/` and `docker compose restart caddy`. `./transcribe check` notes a self-signed certificate and never fails on it.

1. **On the server**, make the key and the request. Replace `<hostname>` with the app's full name, the one people will type:

    ```bash
    openssl req -new -newkey rsa:3072 -nodes -keyout key.pem -out <hostname>.csr -subj "/CN=<hostname>" -addext "subjectAltName=DNS:<hostname>"
    ```

2. **Copy the `.csr` to a Windows machine** and submit it as an account with Enroll on the Web Server template. The CA config string is what `certutil -dump` on that machine calls "Config":

    ```
    certreq -submit -attrib "CertificateTemplate:WebServer" -config "<CA config string>" <hostname>.csr <hostname>.cer
    ```

3. **Copy the `.cer` back to the server exactly as it is**, to a staging folder for now. It is already PEM: `certreq` answers a PEM request with a PEM certificate. Do not run it through `certutil -encode`, which would encode it twice; this has happened.
4. **Check it** on the server, with the CA root from the directory checklist beside it:

    ```bash
    openssl verify -CAfile office-root.pem <hostname>.cer
    ```

    and confirm the certificate and the key belong together by comparing their public keys:

    ```bash
    diff <(openssl x509 -in <hostname>.cer -pubkey -noout) <(openssl pkey -in key.pem -pubout)
    ```

    No output from `diff` means they match.

5. **Create the DNS record for the hostname now**, pointing at the server's LAN address, before anybody tries the name. The zone lives on your domain controllers, and a caching resolver in front of them remembers "that name does not exist" for the zone's negative TTL, usually an hour. A name that is looked up before it exists goes on failing for that long.

### No Hugging Face account is needed

There is no Hugging Face account to make, no model's terms to accept and no token to create. Every model the app fetches is open.

It was not always so, and an older copy of this guide or of somebody's notes may still say otherwise. Until v1.272.0 the install asked for a Hugging Face token, which opened the gate on pyannote, a second model for telling voices apart, whose conditions an account had to accept first. The app stopped using pyannote in v1.270.0 (ADR 0032), and v1.273.0 took it out of the transcription service altogether (ADR 0033): voices are told apart by Nemotron 3 Diarization, whose weights are open.

**If your office gave a token in the past**, three things are still on the server and nothing reads them: the token's file, one line in the service's settings, and pyannote's model (about 33 MB). An upgrade leaves them alone, so that going back a version finds everything it needs. When you are content with v1.273.0 or later, remove them from the Install home, one line at a time:

```bash
sudo rm -f whisperx-service/secrets/hf_token
```

```bash
sudo sed -i '/^HF_TOKEN_FILE=/d' whisperx-service/.env
```

```bash
sudo rm -rf "$(sudo sed -n 's/^WHISPERX_MODELS_DIR=//p' whisperx-service/.env)/hf/hub/models--pyannote--speaker-diarization-community-1"
```

Then sign in to Hugging Face as the account the token belonged to and delete the token there (Settings, Access Tokens). If the account was made only for this, it can be closed.

## 3. Install

### The prepare step (new, and not yet proven)

`prepare.sh`, in the repository's root from v1.231.0, does Steps 0 to 2 below for a fresh Ubuntu server and then starts the install. It runs the same commands as those steps, in the same order, and nothing else.

**Where it stands.** It was written from this guide and tested against stand-ins for the system's commands, and its look-only mode has run on a real server. It has **not** been run from start to finish on a clean machine. Until it has, Steps 0 to 2 by hand are the way this guide stands behind, and the script says the same when it starts. An office that tries it on a machine it can afford to rebuild, and reports what happened, does the next office a favour.

```bash
bash prepare.sh --check-only
```

looks and changes nothing: it prints one list of what the server has and what is left to do. This is safe on any server, including one that is already installed or shared with another project.

```bash
bash prepare.sh
```

looks, then asks before each change, one group at a time, and prints every command before it runs it. Run it as the account that will look after the app, not as root. `--data DIR` and `--home DIR` name the two folders when its proposals are not the ones you want, and `--tag v1.2.3` fetches that Release rather than the newest.

| It offers | When | What it will not do |
|---|---|---|
| Docker with the Compose plugin, from Docker's own repository | There is no Docker | Change a Docker that was installed another way |
| The image store on the Docker volume | Docker holds no image and no container yet | Restart Docker on a server that holds any, yours or another project's |
| The NVIDIA driver, then after a restart the container toolkit and the CDI list | There is an NVIDIA card | Touch a driver that already works, even an older one |
| The `transcribe` account, the data folder and the install home | They are not there | Put the data folder on the operating system's drive without being told to with `--data` |
| The newest Release, fetched into the install home | The install home is empty | Fetch over a checkout that is already there |

After a driver it stops and asks for a restart; run it again afterwards and it carries on. A command that fails stops its own step and says which; run it again when that is put right, since everything already done is found and passed over. On anything but Ubuntu Server 24.04 or newer it only looks. When nothing is left, it starts `./transcribe install`.

### Step 0: prepare Ubuntu

Four things the app needs from the operating system, each with the command that installs it and the check that it worked. A server with no graphics card needs the first and the last (Docker, and the image store's place); the two NVIDIA parts are for a card, now or when it arrives. The commands are the ones the makers publish (`docs/research/ubuntu-preparation.md` has where each was read and when); run them as the compose admin.

**Docker with the Compose plugin**, from Docker's own repository:

```bash
sudo apt update && sudo apt install -y ca-certificates curl && sudo install -m 0755 -d /etc/apt/keyrings && sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc && sudo chmod a+r /etc/apt/keyrings/docker.asc
```

```bash
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
```

```bash
sudo apt update && sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

```bash
sudo usermod -aG docker $USER
```

Sign out and in again so the group takes. Check: `docker compose version` prints a version, and `docker run --rm hello-world` prints a greeting.

**The NVIDIA driver** (only with a card, now or when it arrives):

```bash
sudo ubuntu-drivers install --gpgpu
```

Then reboot. Check: `nvidia-smi` prints the card and a driver of 570 or newer. If it prints an older driver, `sudo ubuntu-drivers list --gpgpu` shows the ones on offer, and `sudo apt install nvidia-driver-<version>-server` picks a newer one.

**The NVIDIA container toolkit with CDI** (only with a card), from NVIDIA's CUDA repository, the one source the shared box's recipe uses for the driver's tools too (the box ledger's §2). The `cuda-keyring` package writes the apt source and its keyring together:

```bash
cd /tmp && curl -fsSLO "https://developer.download.nvidia.com/compute/cuda/repos/ubuntu$(. /etc/os-release && echo "${VERSION_ID//./}")/x86_64/cuda-keyring_1.1-1_all.deb" && sudo dpkg -i cuda-keyring_1.1-1_all.deb
```

```bash
sudo apt update && sudo apt install -y nvidia-container-toolkit
```

```bash
sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml
```

Check: `nvidia-ctk cdi list` prints a line beginning `nvidia.com/gpu=` for the card. `./transcribe install` runs the same check and says so when it is missing, and `./transcribe check` says when a card the stack names has gone from the list. After a driver upgrade, run the `cdi generate` line again and start the stack again, so each container is recreated with the new device nodes. Nothing here runs `nvidia-ctk runtime configure` or restarts Docker: CDI needs neither, and a Docker restart reaches every container on the server, another application's included.

**containerd's image store on the Docker volume** (before the first image is pulled or built). The shared box keeps Docker's images under `/var/lib/docker/containerd`, on the Docker volume rather than the root filesystem, and the setting can only be made while the store is still empty; once populated it moves by hand in an announced window. Set it now, while nothing has been pulled:

```bash
sudo mkdir -p /etc/containerd && (containerd config default | sudo tee /etc/containerd/config.toml >/dev/null) && sudo sed -i 's|^root = .*|root = "/var/lib/docker/containerd"|' /etc/containerd/config.toml && sudo systemctl restart containerd docker
```

Check: `grep '^root' /etc/containerd/config.toml` prints the Docker volume's path. `./transcribe check` notes when the store is still at the package default. A server that is this app's alone may leave it, which the note then repeats at every check.

### Step 1: prepare the server

One `sudo` session, as the compose admin. Replace `<App data folder>` with a folder on the data drive, for example `/data/transcribe`, and `<Install home>` with where the code will live, for example `/opt/gideon-transcribe`.

```bash
sudo useradd --system --no-create-home --home-dir <App data folder> --shell /usr/sbin/nologin --user-group transcribe
```

```bash
sudo install -d -o transcribe -g transcribe -m 0750 <App data folder>
```

```bash
sudo install -d -o $USER -g $USER -m 0755 <Install home>
```

What that did: made a system account called `transcribe` that cannot log in and is not in the docker group, which is the account every part of the app runs as; made the one folder that will hold everything the app stores, owned by that account; and made an empty install folder owned by you. The app makes its own sub-folders inside the data folder when it starts.

Check:

```bash
id transcribe && sudo ls -la <App data folder>
```

`id` prints the account with its numbers; `ls` shows the folder empty and owned by `transcribe`.

### Step 2: clone a Release

Git refuses to clone into a folder that already has files in it, which is why the install home is made empty and why the certificate goes in afterwards. Pick the newest Release from the repository's Releases page; its tag looks like `v1.2.0`.

```bash
cd <Install home> && git clone --branch <tag> https://github.com/TNMD-FDO/gideon-transcribe.git .
```

Check: `ls` shows `transcribe`, `compose.yaml`, `app/`, and the rest.

### Step 3: place the certificate

Skip this step for a self-signed certificate: the install makes it in Step 4. Otherwise, from the staging folder where the certificate waited:

```bash
mkdir -p tls ca && mv <staging>/<hostname>.cer tls/cert.pem && mv <staging>/key.pem tls/key.pem && mv <staging>/office-root.pem ca/office-root.pem && chmod 600 tls/key.pem && rmdir <staging>
```

Check: `ls -l tls ca` shows the three files, the key readable only by you.

### Step 4: run the install

```bash
./transcribe install
```

It first checks what the server has, as one list: the system and its cores and memory, Docker, the Compose plugin, the NVIDIA driver and, with a driver, the container toolkit's CDI list, the `transcribe` account, where the image store is, the room where Docker keeps its images, a data drive, whether port 8443 is free, and whether the four kinds of host it downloads from answer. Docker, Compose and the account are required and it stops without them; everything else is a note that says what to do, and the install goes on (without transcription, when it is the driver or the CDI list that is missing). `./transcribe preflight` prints the same list on its own, before an install or any time after, and changes nothing. Then it prints the ladder from section 1 with this server's row marked, so you see what this install will be before the questions start.

**A first install asks one question and shows one screen** (v1.230.0). The question is the address people will type, which the server cannot work out. Everything else it proposes: port 8443, the server's own LAN address, the server's own network as who may connect, the folder Step 1 made as the data folder (the app account's home), the server's time zone, a self-signed certificate unless the office's own is already in `tls/`, Local admins only, transcription on the server's card when it has one large enough, the Local engine when that card has the room, the fast lane off, and no backup or mail. The screen shows all of it, numbered. Enter accepts it. A number changes one line: a fact is asked there and then, with what is there now; a piece is marked "asked when you go on" (the same number again unmarks it) and is asked in full, as below, once the screen is left, so the pieces are still settled in the order they depend on each other. A piece you did not mark runs the same code as if you had pressed Enter at each of its questions, and prints one line saying what was set, with any warning it had. What the server cannot propose it still asks: the LAN address or the network when it cannot find them, the data folder when the operating system's drive is all there is, and which card when there are several.

`./transcribe install --reconfigure` asks every question, one after another, each with what is there now, as it always did. These are the questions, whichever way they are reached. For every question with fixed answers the first letter is enough, in any case, Enter takes the default in brackets, and an answer that matches nothing is asked again:

- the address people will type, the port, the server's LAN address to listen on, which networks may connect, the App data folder and the time zone. Right after the address it says whether that name is in DNS yet as this server sees it, since a name looked up before it exists can go on failing for an hour. A data folder on the same drive as the operating system is pointed out in amber with the reason, and the install asks whether to use it anyway, with no as the default;
- the certificate: the office's own already in `tls/` (`own`), or a self-signed one made now (`self-signed`);
- whether directory sign-in is on, and if so the directory's address, the bind account and its password, the base DN, and the two groups; no means Local admins only;
- the card: with a driver it lists the cards, numbered, with their memory, and asks whether to use one for transcription now; with one card, Enter takes it, and with several you give its number in the list (the service keeps the card's UUID, never its number, because numbers move between reboots). Without a driver, or with no for now, transcription is not installed and it says the one command that adds it later;
- the AI assistant's engine, asked in every install as one plain question, whether the office runs Gideon Transcribe on its own: `local` (this server runs the assistant's model itself; offered when a card here can hold it, with the sum for that card shown first), `shared` (an engine your office already runs, which needs no card here: the Docker network it listens on, its address, its model name and its token), or `none`. One engine or the other, never both;
- with a card: whether to turn on the fast lane, after it says whether the card has the 8 GB to spare;
- the backup target and the mail relay, each with Enter for none.

Nothing you type leaves the server, and none of it is ever committed to the repository. The random secrets the app needs, the database password and the like, it makes itself; nobody types them.

It writes two environment files, `.env` here and `whisperx-service/.env`, and the secret files under `secrets/` and `whisperx-service/secrets/`. Then it prints what is left, in order, for the pieces this install has, and asks **Do the rest now?** Yes runs Step 5 for you; no leaves it for `./transcribe bring-up` when you are ready.

If you run it a second time it refuses to overwrite anything. `./transcribe install --reconfigure` is how you change the office facts later, and `./transcribe directory` changes only the directory ones.

### Step 5: bring it up

One command runs the whole of this step in order, stopping at the first thing that fails with a line saying what to do, and it is safe to run again from where it stopped:

```bash
./transcribe bring-up
```

(`./transcribe bring-up --build` builds the images on the server instead of pulling them.) It pulls the images, proves the card and fetches the models when transcription is on, starts everything, makes the Local admin when there is none (it asks you for the password), and ends with `./transcribe check`. The install offers to run it for you at the end of its questions. The same steps by hand, for a reader who wants to see each one:

**Get the images.** Compose pulls the app's five images from the registry (the app, the transcription service, and the diarizer and the two recognisers beside it), and the upstream ones (the database, the web server, the upload sidecar):

```bash
docker compose pull
```

If the registry cannot be reached from your server, or nothing is published there yet, build the five images on the server instead. It takes twenty to forty minutes the first time and is mostly waiting:

```bash
docker compose build
```

**Prove the card** (with transcription): the service's self-test names the card, its memory and driver, and says whether the pinned stack has been verified on that generation:

```bash
docker compose run --rm whisperx selftest
```

**Fetch the models** (with transcription). About 16 GB, once, into the App data folder (the Whisper models, the diarizer's, from v1.160.0 the Qwen3-ASR recogniser's two, about 5.3 GB, and from v1.320.0 Cohere Transcribe, 4.1 GB, which writes the words of every upload unless the Panel's Recogniser for uploads is set back to Qwen3-ASR). Every model is open, so the fetch needs no account and no token:

```bash
docker compose run --rm whisperx pull
```

**Start everything:**

```bash
docker compose up -d
```

With a shared engine named, the stack joins that engine's Docker network at every start. While that network is absent (its stack not installed yet, or removed), `./transcribe bring-up` starts the stack without it and says so; the AI assistant shows as unreachable on the Status page until the network is back and the stack is started again, which rejoins it (v1.137.0).

**Make the Local admin.** An Admin account kept inside the app, for reaching the Admin panel when the directory is down. Give it a long password and keep that where the office keeps such things:

```bash
docker compose run --rm app create-local-admin
```

**Check it all:**

```bash
./transcribe check
```

Section 4 says what each line of that means. When every line passes, the app is installed. An install without a card ends with notes, not failures: transcription not installed, and the self-signed certificate if you chose one.

### Add a piece later

Every piece is added on the server with one command, which asks its own questions, writes what it needs, starts what it starts and checks it:

```bash
./transcribe pieces
```

lists the pieces with their state (on, off, not installed) and the command for each, and the Panel's Status page shows the same list. Then one of:

```bash
./transcribe add transcription
```

when the card and its driver are in: it lists the cards, names one, pulls the two images, runs the self-test, fetches the models, starts the service and the diarizer, and checks that the service answers. Recordings uploaded while there was no card are picked up within a minute. `./transcribe add engine` (below, the Local engine or a shared one), `./transcribe add fast-lane`, `./transcribe add directory`, `./transcribe add mail` and `./transcribe add backup` are the rest. `./transcribe remove transcription`, `fast-lane` or `engine` stop a piece and free its memory; the directory, mail and the backup are changed by running `add` again.

**When the hardware changes**, the paths are these, one command each:

| The change | What it opens | The command |
|---|---|---|
| A card goes into a server that had none | Transcription; the recordings that waited are picked up within a minute | Step 0's driver and toolkit, then `./transcribe add transcription` |
| A card of 72 GB or more is in, or a second card of 48 GB | The AI assistant on the Local engine, vision included | `./transcribe add engine`, answer `local` |
| The office runs an engine on the LAN | The AI assistant, with no card here at all, or beside a small card | `./transcribe add engine`, answer `shared` |
| 8 GB to spare on the card | The fast lane | `./transcribe add fast-lane` |
| A bigger card replaces the one the install fitted | A larger batch size, and perhaps the engine or the fast lane | Step 0's `cdi generate` line, then `./transcribe add transcription` again; it refits the batch size. `./transcribe check` says when a card has room for a larger batch size than it is set to |
| A card is taken out | Nothing fails: uploads wait again | `./transcribe remove transcription` |

### The fast lane

A second copy of the transcription service for what must not wait behind a long job: a recording made in the app, and later the interpreter. The install asks whether to turn it on; the answer is no unless you say yes, and nothing is lost without it but the waiting. It needs about eight gigabytes of the card's memory. Later, or to change your mind (`./transcribe add fast-lane` is the same):

```bash
./transcribe fast-lane on
```

```bash
./transcribe fast-lane off
```

The admin guide's "The fast lane" section says what it does and what the Status page shows.

### The Local engine

The AI assistant (summaries, chat, translation to English, proposed events, the memo, vision) needs a language-model engine. The install asks one question: does this office run Gideon Transcribe on its own?

- **local**: this server runs the assistant's model itself. Nothing else is needed. This is the answer for an office with no engine of its own.
- **shared**: the office already runs an engine. The app is pointed at it and no model is loaded on this server for the assistant. `./transcribe engine` asks for its network, address and model name.
- **none**: no assistant for now. Transcription and cases work; summaries, chat and translation to English wait until there is an engine. `./transcribe add engine` asks again later.

An installation uses one engine or the other, never both.

**What "local" needs.** The model is Qwen3.8-27B, 31 GB, downloaded once into the app data folder, the same model the office that wrote the app uses (ADR 0031). It needs room on a graphics card:

| The server has | What happens |
|---|---|
| One card of 72 GB (the least) | The model runs beside transcription on that card. Room for about 8 one-hour recordings being read at once, or one of six hours. |
| One card of 96 GB (the one to buy) | The same, with about twice the room, and the fast lane's place kept. |
| Two cards or more | The install lists every card and offers to give the model a card to itself (any card of 48 GB or more with nothing else on it). The model is never split across two cards. It proposes the place with the most room; you may choose another. |
| One card under 72 GB | "local" is not offered. Choose "shared" or "none". |

The install prints the sum for your card before you answer: what transcription takes, what the model takes, and what is left as the assistant's **working room**. The working room is what limits how many people can use the assistant at once. When it is full a request waits its turn; nothing fails. The figures were measured in a load test on 2026-12-14, on a 96 GB card at the share a 72 GB card gives; what was measured, and what was not, is in `docs/research/local-engine-model.md`.

**After the install.**

1. `./transcribe logs vllm` shows the download. The first start takes some minutes: about eight where it was measured, five of them fetching the 31 GB. A later start, with the model already on the disk, takes about a minute and a half.
2. `./transcribe check` says when the engine is healthy.
3. On the Panel's **Status** page, press **Test connection**. It should answer "ready".
4. On **Settings, AI assistant**, turn the **AI assistant** toggle on.

To turn the Local engine on later, on a server installed without it:

```bash
./transcribe engine local on
```

It lists the cards, shows the sum, asks which card when more than one can hold the model, writes a token for the engine if none is stored, starts it, and points the Admin panel's Engine address and Model name at it. It ends by printing the two commands that stop the model again. While the Local engine is on, the Panel greys the Engine address and Model name: changing engines is a command on the server, because that is what also stops the model. The admin guide's "Changing engines" has every case.

```bash
./transcribe engine local off
```

stops the engine and frees the card, and says what the card has free afterwards. What it does to the panel depends on where the AI assistant points. If the panel still points at the Local engine, the app is left using no engine: the panel's Engine address and Model name are cleared and the AI assistant toggle is turned off, so nobody sees a button for an engine that is not there and the Status page reads "off; no engine is configured". If the panel already points at another engine, because the office moved to one and left its own model running, the model is stopped and the panel is left exactly as it is, so the assistant carries on with the engine it has. If the app does not answer, the panel is left alone and the command says it could not be read. Either way the command says which it did. A model that is loaded holds its share of the card for as long as it runs, whether or not anyone asks it anything, so an office that stops using the Local engine stops it with this command rather than leaving it. The weights stay on disk for the next `on`; delete `<App data folder>/models/vllm` to free the space. Switching to a shared engine is `./transcribe engine` as above: it asks for the engine's address and model name and writes them into the panel, and it stops a running Local engine in the same step and says what that freed, since the two are never on together.

### The backup

`./transcribe install` asks for the backup target and the Operator address after the engine. With a target named it makes the store account's key when there is none and prints the public half to paste into the store, generates the repository password, records the store's host key and prints its fingerprint to compare, makes the repository on the store, and writes the three host timers. The admin guide's Backups chapter has the store's side, in order, and what goes into the password manager before the first copy. Then, with the stack up:

```bash
./transcribe backup
```

```bash
./transcribe restore-drill
```

Leave the target empty to run without backups; the Status page says so in red until one is set with `./transcribe install-backup`.

### The mail

After the backup, `./transcribe install` asks four plain questions: the relay's host and port; whether it needs a sign-in (then the name, and the password typed hidden into `secrets/smtp_password`); the sender address; and the Operator address. The relay is your office's own mail relay; it must accept mail from the server's address and let the sender address through, which `./transcribe check` proves by sending one test message to the Operator address. Before the install, fill the `mail` attribute for every member of the Sign-in group in the directory: that is the only place the app reads an email address from, and `check` counts who still lacks one.

Leave the relay empty to run without mail. The install says what that loses: no retention digest, no other notification, and no Operator mail; the app's pages show everything a message would say. `./transcribe install-mail` asks the questions again later.

### The street map

The Map tab on a case (v1.187.0) draws the cameras' paths on a street map when one is installed, and on plain ground otherwise. The map is one file on the office's own server, and one command fetches it (v1.232.0):

```bash
./transcribe basemap fetch
```

It offers the whole United States with its territories (about 20 GB; Puerto Rico, the US Virgin Islands, Guam, the Northern Mariana Islands and American Samoa are all in it) or only the states and territories you name (0.1 to 1.5 GB each). It says the real size before it fetches, and the map already in place stays until the new one is whole. The install does not run it for you: the app works without it, and the whole country is about half an hour of downloading. The app itself never fetches the map; this command is an Admin's, run when the office wants it and again to refresh it.

It needs a road to one more host, `build.protomaps.com` (the appendix). Where there is none, or for a map of your own cutting, the admin guide's **Maps** section gives the way by hand: a file cut on a workstation and placed with `./transcribe basemap /path/to/basemap.pmtiles`.

The file goes under `APP_DATA_DIR/maps/` (made by `./transcribe folders`), and the Status page says what the office holds.

## 4. Check

`./transcribe check` runs every smoke check and prints a plain report. Run it whenever something seems wrong; it never changes anything. It opens with the pieces table (the same one `./transcribe pieces` prints and the Status page shows), then each line is `pass`, `amber`, or `FAIL`, and a failure says what to do. A piece that is not installed is a note, never a failure.

**The server**

| Line | What it means |
|---|---|
| the transcribe account exists and is not in the docker group | The account the app runs as is there, and cannot control Docker. |
| the app data folder is transcribe's, mode 750 | The one folder that holds everything is owned by the app and private. |
| scratch/, cases/, uploads/ are transcribe's | The sub-folders the web server is handed read-only are owned by the app, so it can write into them. |
| the checkout is at the release tag vX.Y.Z | The code is a Release, not somebody's edits. "not at a release tag" means the install did not follow this guide. |
| the disk has N GB free | Free space on the data drive. Amber under the minimum the app keeps. |

**The name and the certificate**

| Line | What it means |
|---|---|
| hostname resolves | DNS answers for the app's name. |
| the certificate is good until DATE | Its expiry. Amber within a month; the admin guide has the renewal. |
| the certificate names hostname | The certificate is for the right name. |
| the certificate is self-signed: every workstation must trust tls/self-signed-root.pem | A note, not a failure. Replace it with the office's own when you have one. |

**The containers**

| Line | What it means |
|---|---|
| every container is running | Every part of the stack is up and healthy. A failure names the one that is not; `./transcribe logs <name>` shows why. |

**The directory**

| Line | What it means |
|---|---|
| Bind as the bind account | The app can sign in to the directory. |
| Read the Sign-in group: N member(s) | It can see who may sign in. Zero members means nobody can. |
| Read the Admin group: N member(s) | The same for Admins. |
| Resolve a member of the Sign-in group | It can turn a member into a person with a name and address. |
| Find that member under the search base | The base DN is right. |
| The nested rule on the Sign-in group | Groups inside the group count, as they should. |

**The WhisperX service**

| Line | What it means |
|---|---|
| the service answers | The transcription service is up, has its models, and can see the card. |

**Email**

| Line | What it means |
|---|---|
| the relay HOST accepted a test message to ADDRESS: REPLY | One message went through to the Operator address; the relay takes mail from this server and lets the sender through. A failure names the reason. |
| every one of the Sign-in group's N members has a mail value | Everybody who may sign in can be mailed. Amber names who cannot; fix it in the directory. |
| note SMTP_HOST is empty, so the app sends no mail | Mail is off; nothing else is checked. |

The last line is either `Everything checked passed.` or a count of what did not.

## 5. First sign-in

1. **Open the address** in a browser on an office computer: `https://<hostname>:<port>/`. The port is 8443 unless you changed it. The sign-in page appears with no certificate warning; a warning means the CA root is not trusted by that computer, which is a workstation matter and not the server's.
2. **Sign in as the Local admin** you made. You land on Home. **Panel** in the rail opens the Admin panel; its **Status** page should be green all the way down. **Test directory connection** on that page runs the directory checks from inside the app.
3. **Sign out and sign in as an ordinary user**: somebody in the Sign-in group who is not in the Admin group. This matters, because it is the only way to see that ordinary sign-in works and that a user sees no Panel link. If you have no such person yet, add one to the group for the test.
4. **Upload one recording** as that user, a short one, and watch it through: the Batch page shows it uploading, prepared, in line, transcribing, and done. Open it in the viewer, play it, and download the transcript. That is the whole app, once round.
5. Sign out. The dialog says the recording will go, and it does. That is by design: nothing a user does not put in a case outlives their session.
6. **If the office keeps voices per unit** (the Admin's switch Keep voices for the unit, Off as shipped), tell the app how your directory marks the units: Panel, Settings, Sign-in, the **Units** box, one line per unit in whichever form your directory fits, with made-up examples: `Appeals | OU=Appeals,OU=Staff` for a folder per unit, `Trial | group=Trial Attorneys` for a security group per unit, `Trial | department=Trial Division` for an attribute, or `Office | everyone` for one book. Press **Check directory now** on the same page: it lists who landed in which unit and who landed nowhere, with their folder chains, so you can see the lines working before anyone signs in again. Anyone the directory cannot place is pinned by hand on the People page. The admin guide has the detail.

## 6. When it fails

| What you see | What it means | What to do |
|---|---|---|
| `there is no docker on this server; the install guide's Step 0 installs it` | Docker is not installed. | Step 0's Docker commands, then `./transcribe install` again. |
| `the docker compose plugin is not installed, or this account is not in the docker group yet; the install guide's Step 0 has both` | Docker is there without its Compose plugin (a `docker.io` package, or a Docker installed another way), or the group was added and this session has not seen it. | Step 0's Docker commands install both; sign out and in again after `usermod`; then `./transcribe install` again. |
| `there is no transcribe account; the install guide's Step 1 makes it` | Step 1 was skipped. | Run the `useradd` in Step 1, then `./transcribe install` again. |
| `nvidia-smi is not on this server: no transcription until a card and its driver are added` | A note at install: the NVIDIA driver is not installed, there is no card, or the machine has not been rebooted since. The install goes on without transcription. | When the card is in: install the driver, reboot, check `nvidia-smi` prints the card, then `./transcribe add transcription`. |
| `the container toolkit's CDI list is empty or nvidia-ctk is missing` | The driver is in but Docker cannot hand the card to a container yet. A note at install; the self-test would fail later without it. | Step 0's container toolkit commands, then `./transcribe add transcription` (or `./transcribe install --reconfigure`). |
| `this is Ubuntu 22.04; the install guide is written for Ubuntu Server 24.04 or newer` (or another system named) | A note: the guide's Step 0 has not been walked on this system. | On an older Ubuntu, upgrade it first. On another system the app may well run, but Step 0's commands are yours to translate. |
| `N cores and M GB of memory; the app wants about 4 cores and 16 GB` | A note: the server is smaller than the guide's own estimate in section 1. | It may serve a small office; watch `./transcribe status` under load, and add memory before adding people. |
| `only N GB free where Docker keeps its images: an image cannot be built here with under 40 GB` | A note at install; a stop at an upgrade that has to build. | Make room on that disk, or move Docker's data to a larger volume before the first image. `./transcribe tidy` frees this project's own old images and build cache. |
| `N GB free where Docker keeps its images; the guide asks for 100 GB there` | A note: enough to build once, not enough to keep two tags and the build cache comfortably. | The same, when convenient. |
| `no drive apart from the operating system's was found` | A note: the server has one filesystem. Recordings fill a drive, and a full operating system drive stops the whole server. | Add a data drive and mount it before the install, or go on and move the data folder later. The install asks again at the data-folder question. |
| `port 8443 is already in use on this server` | A note before an install: something else listens there. | Answer the install's port question with another port, or stop what holds it (`sudo ss -ltnp` shows what). |
| `build.protomaps.com does not answer from here: the street map cannot be fetched` | A note before an install only, and never needed by one: the street map is fetched by its own command when the office wants it. | Open the road for `./transcribe basemap fetch`, or leave it shut and place a file cut on a workstation by hand (the admin guide, Maps). |
| `<host> does not answer from here` | A note: the server cannot reach one of the hosts it downloads from (the appendix). The line says what cannot be fetched. | Open the road in the office's firewall or proxy for the install and for upgrades; nothing is needed from those hosts at run time. |
| `<name> is not in DNS yet, as seen from this server.` | A note right after the address is typed. | Create the record pointing at the server's LAN address before anybody tries the name (section 2, the certificate request, step 5). The install goes on either way. |
| `There is no certificate in tls/ yet` from `bring-up` | The stack cannot start without one. | Put the office's `cert.pem` and `key.pem` in `tls/`, or `./transcribe tls self-signed`, then `./transcribe bring-up` again. |
| `bring-up` stops part way | One step failed; the line above says which and what to do. Everything before it is done. | Fix it, then `./transcribe bring-up` again: every step is safe to run twice. |
| `Waiting for the card` on a recording's row | Transcription is not installed on this server, and the recording is kept until it is. | `./transcribe add transcription`; the recording is picked up within a minute. |
| `not yet verified on this generation` from the self-test | The stack has been measured on one generation of card; yours is another, which it is expected to run on. A warning, not a failure. | Run it; when it works, add your card to `docs/research/graphics-cards.md` by a report or a pull request. |
| `That card has N GB, which is not enough` | Under 16 GB the service and the diarizer do not fit. | A bigger card; CPU-only transcription is not offered. |
| `Recording needs the transcription piece` (in the app) | Record and Record now cannot wait for a card the way an upload can. | The same. |
| `transcription is not installed (no card yet)` from `check` | A note, not a failure: the office chose to install without a card. | Nothing, until the card arrives. |
| `There is already a .env here.` | `install` was run before. | It will not overwrite anything. `./transcribe install --reconfigure` changes the office facts; `./transcribe directory` changes only the directory. |
| `skipped: no HuggingFace token, so the licence gate cannot open` (during the model fetch, before v1.273.0 only) | The fetch passed over pyannote, a model the app no longer uses. From v1.273.0 the line is gone, with the model. | Nothing to do. Upgrade to v1.273.0 or later to stop seeing it. |
| `user: <uid>:<gid>` or `/replace/with/the/app-data-folder` in a `docker compose` error | An install from a tag before v1.82.1 left the service's environment file half written. | `./transcribe upgrade` to v1.82.1 or later completes `whisperx-service/.env`; or fill in `WHISPERX_UID`, `WHISPERX_GID`, `WHISPERX_MODELS_DIR` and `WHISPERX_STATE_DIR` by hand. |
| `There is no Docker network called '...' on this server.` | The engine's network was mistyped, or the engine's own stack is not running. | `docker network ls` lists them; start the engine's stack first, then `./transcribe engine`. |
| `The AI assistant refused the connection. Ask IT.` (in the app) | The engine wants a different token from the one in `secrets/llm_api_token`, or the file is empty. | `./transcribe engine`, paste the engine's token, then `docker compose up -d`. |
| The Status page says `AI assistant: unreachable since ...` | The engine is down, or `llm-worker` is not on its network. | Check the engine's own stack; `./transcribe check` proves the network membership; `./transcribe engine` fixes it. For the Local engine, `./transcribe logs vllm`: the first start downloads the model and takes minutes. |
| `the engine token file is empty` in `./transcribe logs vllm` | The Local engine refuses to start without a token. | `./transcribe engine local on` writes one when the file is empty. |
| `error from registry: denied` during a pull | The five images are not published, or the server is not signed in to the registry. | Nothing. Compose falls back to building them on the server, which is slower and otherwise the same. |
| `The registry had nothing to give, so the images are built here.` | As above, during an upgrade. Not an error. | Wait. Ten to twenty minutes the first time. |
| `The build failed, so the upgrade stops here.` | Building an image on the server failed. The old containers are still running. | Read the message above it. Usually the server cannot reach one of the appendix's hosts. `./transcribe rollback <the tag you were on>` puts the checkout back. |
| `There is no release called vX.Y.Z.` | The tag does not exist, or the server cannot reach GitHub. | Check the tag on the Releases page, and that `github.com` is reachable from the server. |
| `... is not the build the release recorded` | The registry served an image whose identity differs from the one the Release was built as. Nothing was started. | Do not ignore it. `./transcribe upgrade <tag> --build` builds from the Release's own source instead. Tell whoever looks after the repository. |
| `This release carries no digest record` | The Release's workflow has not finished publishing yet, or the Release is from before v1.0.0. | Not an error. Wait for the Release to appear on GitHub and upgrade again, or go on if you are content with the pull. |
| `A job is running. An upgrade restarts the app, so wait for it.` | Somebody's transcription is in progress. | Wait for it. The Queue page in the panel shows what is running. |
| The upgrade ends without a word after "the checkout is at ...", and `./transcribe status` still shows the old release's images | The checked-out script stopped part way (a v1.2.1 script did this on a "Permission denied" it could not report). The checkout moved and nothing was rebuilt. | `git fetch --tags && git checkout <the tag you want>`, then `./transcribe upgrade <the same tag>`. The upgrade is safe to run twice. |
| `There are local edits to tracked files here.` | Somebody changed a file in the install home by hand. | `git status` in the install home shows which. Nothing office-specific belongs in a tracked file; it belongs in `.env`. Put the edit somewhere else, then upgrade again. |
| Compose says `is a directory` and nothing else | `COMPOSE_FILE=` is in `.env` with nothing after it. | Delete that line, or put a `#` in front of it. It must be left out entirely, not set empty. |
| `hostname does not resolve` | The DNS record is missing, or was looked up before it existed and the negative answer is cached. | Create the record; flush the resolver's cache, or wait up to an hour. |
| `Bind as the bind account` fails | The bind account's name or password is wrong, or the CA root does not match the domain controllers' certificates. | Do not keep trying passwords; the domain may lock the account. Check `LDAP_CA_FILE` is the right root, then `./transcribe directory`. |
| `Read the Sign-in group: 0 member(s)` | The group is empty, or the DN is wrong. | Add a member in the directory; check the DN against `.env`. |
| `the service did not answer` | The transcription service is down. | `./transcribe logs whisperx`. The usual causes: the models were not pulled (`docker compose run --rm whisperx pull`), or the card's UUID in `whisperx-service/.env` is wrong (`nvidia-smi -L` lists them). |
| `the diarizer container is not answering` (in the app, on a recording that failed) | The diarizer beside the transcription service is down or still loading its model. | `docker compose ps diarizer`, then `./transcribe logs diarizer`. It loads for about a minute after a start; if it stays down, the Nemotron weights were not pulled. Until it is back, an Admin can choose the pyannote diarizer on the Panel if the token was given. |
| The Installation page says the release is `not tagged` | The server is running code that was not installed by `./transcribe upgrade`. | `./transcribe upgrade <the newest tag>`. |
| Uploading is paused because the server is low on space | Free space on the data drive is under the minimum the app keeps. | Free space, or have users clear finished batches. The minimum is a setting on the panel's Limits page. |

## 7. Upgrade

From v1.85.1 the upgrade hands over to the release it has just checked out for its second half, so every step a release adds to the upgrade runs at the upgrade that brings it in. Upgrading from a release before v1.85.1 runs that release's own steps once more, as it always did; the release after that runs the new ones.

Upgrades come as Releases on GitHub. The app never checks for them and never phones home, so somebody has to hear about them: on the repository's page, **Watch**, **Custom**, **Releases**, and GitHub emails you when one is published.

Each Release's notes open with two fixed lines, and you read them before you do anything:

```
Models: unchanged
Database: migrates
```

`Models: changed` means the upgrade fetches models again, which takes a while. `Database: migrates` means the database changes when the app starts; it does that on its own, and there is no separate step.

Then, from the install home, with nobody's transcription running:

```bash
./transcribe upgrade <tag>
```

It refuses if a job is running or if a tracked file has been edited by hand. Then it takes a dump of the database and a copy of your configuration into the backup folder under the App data folder, fetches the tag and checks it out, reads the two lines out to you, pulls the images (or builds them if the registry has nothing), starts everything, removes the images of every Release but this one and the one before it along with this app's own build cache records, restarts the web server so it re-reads its configuration, fetches models if the Release said to, and ends with `./transcribe check`. A build refuses to start with less than 40 GB free on the root filesystem, where Docker keeps images and build cache, because a WhisperX build that runs out of room stops every container on the server; `./transcribe tidy` makes room by hand between upgrades, touching only this app's images and cache.

When it pulls, it also checks that what arrived is what the Release was built as. Every Release from v1.0.0 records the exact identity of its images (two until v1.79.0, three from v1.80.0), and the upgrade compares the pulled images against that record before it starts anything. A mismatch stops the upgrade and prints both identities; the way on is `./transcribe upgrade <tag> --build`, which builds from the Release's own source instead of trusting the registry. A Release with no record, which is every one before v1.0.0, is said so, and the upgrade goes on.

**Nothing is ever pushed from a workstation to the server, and nothing is ever copied over the install folder.** This command is the only way code reaches the server.

## 8. Roll back

If a Release is wrong for you, go back to the one before:

```bash
./transcribe rollback <the tag you were on>
```

It refuses while work is running, takes a dump, checks that tag out, writes it as the release the stack runs, pulls or builds that release's images, and starts them. Run without a tag, it lists the tags this server knows about. (Before v1.132.0 the rollback left the newer release's images running under the older tag's files.)

Rolling back the code does not roll back the database. Usually that does not matter, because the old code reads the new database happily. When it does matter, the app will not start after the rollback, and the fix is the dump the upgrade took before it changed anything:

```bash
./transcribe restore-dump <App data folder>/backup/pre-<the tag you left>.dump
```

It asks you to type `yes`, because it replaces everything in the database with what is in that file, and then starts everything again.

## 9. Uninstall

Nothing was installed outside the install home and the App data folder except three backup timers: Docker's own restart policy is what brings the app back after a reboot, and the install wrote `transcribe-backup`, `transcribe-backup-weekly` and `transcribe-backup-drill` (a service and a timer each) into `/etc/systemd/system/`, enabled only while a backup target is named. Stop and remove them first:

```bash
sudo systemctl disable --now transcribe-backup.timer transcribe-backup-weekly.timer transcribe-backup-drill.timer; sudo rm -f /etc/systemd/system/transcribe-backup*.service /etc/systemd/system/transcribe-backup*.timer; sudo systemctl daemon-reload
```

Stop and remove the containers and their networks, from the install home:

```bash
docker compose down
```

Remove the data, if you mean to. This is the database, every recording, every case, the models, and the backups. There is no way back from it:

```bash
sudo rm -rf <App data folder>
```

Remove the code and the configuration:

```bash
sudo rm -rf <Install home>
```

Remove the account:

```bash
sudo userdel transcribe
```

The directory objects from Section 2 and the certificate are yours to remove or keep.

## 10. Appendix

### Every environment key

`.env` in the install home, written by `./transcribe install`. The example beside it, `.env.example`, has the same keys with a comment above each; it is the only environment file in the repository. Nothing here is ever committed.

**The address, and who may reach it**

| Key | Meaning |
|---|---|
| `APP_HOSTNAME` | The app's name in your DNS, which is also the name on its certificate. |
| `HTTPS_PORT` | The port it answers on. 8443 by default, so it can share a server with something on 443. |
| `BIND_ADDRESS` | The server's own LAN address, which the port is published on; the install suggests it. Never empty and never every interface: the stack refuses to start without one (v1.137.0). |
| `ALLOWED_CLIENT_CIDRS` | The client networks allowed in, separated by spaces. Everyone else gets 403 with no page. |

**The folder and the account**

| Key | Meaning |
|---|---|
| `APP_DATA_DIR` | The App data folder: uploads, working files, the database, the models, the service's state, and the backups. On the data drive. |
| `APP_UID`, `APP_GID` | The `transcribe` account's numbers, from `id transcribe`. Every part of the app runs as this account. |
| `TZ` | The office time zone, so schedules run at office-local times. The host stays on UTC. |

**The database**

| Key | Meaning |
|---|---|
| `POSTGRES_DB`, `POSTGRES_USER` | The database's name and the account that made it. |

**Secret files.** Each holds one secret and nothing else. The install makes the random ones and asks for the ones a person holds.

| Key | Meaning |
|---|---|
| `DJANGO_SECRET_KEY_FILE` | The app's own signing key. Random, generated at install. |
| `POSTGRES_PASSWORD_FILE` | The database password. Random, generated at install. |
| `WHISPERX_TOKEN_FILE` | The token the app presents to the transcription service. Generated at install. |
| `LDAP_BIND_PASSWORD_FILE` | The bind account's password, typed at install. |
| `LLM_API_TOKEN_FILE` | The AI assistant's engine token. |

**The transcription service**

| Key | Meaning |
|---|---|
| `WHISPERX_URL` | Where the service answers, on its own Docker network. It publishes no port and has no hostname. |
| `WHISPERX_FAST_URL` | The fast lane's address, `http://whisperx-fast:8000` while it is on, empty otherwise. `./transcribe fast-lane on` and `off` write it. |

**The office directory.** Set at install, shown read-only in the panel, never edited there.

| Key | Meaning |
|---|---|
| `LDAP_ENABLED` | `true` for directory sign-in; `false` for an evaluation with Local admins only. |
| `LDAP_SERVER_URI` | The directory by domain name over LDAPS, `ldaps://<your domain>:636`, never one controller. |
| `LDAP_CA_FILE` | The office CA root as PEM, `./ca/office-root.pem`. Empty means the system trust store, for an office whose certificates come from a public authority. |
| `LDAP_BIND_USER` | The bind account's User logon name. |
| `LDAP_SEARCH_BASE` | The domain's base DN, under which people are found. |
| `LDAP_SIGNIN_GROUP` | The Sign-in group's full DN. Membership, nested or direct, grants sign-in. |
| `LDAP_ADMIN_GROUP` | The Admin group's full DN, or blank for no group-held Admins. |

**Running**

| Key | Meaning |
|---|---|
| `LOG_LEVEL` | `INFO` says what happened, to which id, and how long it took. It never prints transcript text, file names, or anything a user typed, and the libraries that would (the queue, the engine client) are held at WARNING whatever this says. |
| `MEDIA_THREADS_PER_JOB` | How many processor threads one piece of media work may use. Media work never uses the card. |
| `MEDIA_CONCURRENT_JOBS` | How many pieces of media work run at once. These two are how you keep some of the server for everything else. |
| `MEDIA_WORKER_CPUS` | The most processors the media worker may use, written by the install and the upgrade from the host's own count, forty at most (v1.137.0). |
| `GUNICORN_WORKERS` | How many web processes answer pages (v1.181.0). Four as shipped answers about 100 busy people comfortably; the processes, not the server, set the ceiling. Raise the app's memory limit in `compose.yaml` with them. |
| `GUNICORN_THREADS` | How many threads each web process runs (v1.181.0). Four as shipped. |
| `BUILD_CACHE_GB` | How much build cache this project's own Docker builder keeps between upgrades, in gigabytes; the newest records up to this, so an upgrade that builds rebuilds only what changed. One build of the four images left about 50 GB (a fifth image from v1.320.0, not yet measured); 60 as shipped. Lower it on a small Docker disk (v1.137.2). |
| `OLD_CACHE_PRUNED` | Written by the upgrade when the records this project's builds left in the daemon's shared build cache before v1.137.0 have been pruned: the round of the prune that ran (2 at v1.137.3). Leave it. |
| `RELEASE_TAG` | The Release this server is running. Written by `./transcribe upgrade`, never by hand. Empty on a first install. |

**The AI assistant's engine.** The assistant talks to a language-model engine that is either one your office already runs or one this stack starts. Without either, the assistant stays off and everything else works.

| Key | Meaning |
|---|---|
| `LLM_NETWORK` | The Docker network the engine is reached on. |
| `BACKUP_TARGET` | The backup store, as `sftp:<account>@<store>:/<folder>`; empty means backups are off. The admin guide's Backups chapter has the store's side. |
| `BACKUP_SSH_KEY_FILE`, `BACKUP_KEY_FILE`, `BACKUP_KNOWN_HOSTS_FILE` | The store account's private key, the repository password, and the store's host key, each a file under `secrets/`. The first two never ride in a backup: a fresh server gets them from the office's password manager. |
| `BACKUP_KEEP_DAYS`, `BACKUP_LOCAL_DUMPS` | Nightly copies kept on the store (30) and dumps kept on the server (7). |
| `BACKUP_TIME`, `DRILL_TIME` | When the nightly backup runs (02:00) and when the weekly check and the monthly drill run (04:00, Sundays). Written into the host's timers; after a change, `./transcribe install-timers`. |
| `MODEL_SCAN_TIME` | When the nightly Model scan runs (05:30): every model file read without being loaded, and the Operator address told when one is new, changed, gone or fails. Written into the host's timer; after a change, `sudo ./transcribe install-timers`. The admin guide's section The Model scan has the rest. |
| `OPERATOR_EMAIL` | The Operator address: the backup reports, each night the cases whose owner has left, the test message, and the Reply-To on every message; empty means no Operator mail. |
| `SMTP_HOST`, `SMTP_PORT` | The office's mail relay and its port (25). An empty host means the app sends no mail at all. |
| `SMTP_STARTTLS` | `auto` (upgrade to TLS when the relay offers it, require it when a password is set), `always`, or `never`. |
| `SMTP_USER`, `SMTP_PASSWORD_FILE` | The relay's sign-in, only when it wants one; the password lives in `secrets/smtp_password`, written by the install. |
| `MAIL_FROM` | The sender, shown as "Gideon Transcribe <address>". Required when `SMTP_HOST` is set. |
| `COMPOSE_FILE` | Which compose files Compose reads. Left out entirely for most offices; uncommented only for a shared engine. Never set empty: Compose reads an empty value as a path and refuses to start. |
| `CARD_MEMORY_GB` | The transcription card's memory in whole gigabytes, written by the install when a card is named (and once by the upgrade for an install from before v1.92.0). The Installation page reads it to say what the card opens and what the next size up would. Empty on a server with no card. |
| `COMPOSE_PROFILES` | A comma-separated list of the pieces that start with the stack. `transcription` is the transcription service and the diarizer (written when the install names a card, or by `./transcribe add transcription`); `llm` starts the Local engine (`./transcribe add engine`, or `engine local on` and `off`); `fast` starts the fast lane (`./transcribe add fast-lane`, or `fast-lane on` and `off`). Empty means none: an install without a card. |
| `LLM_LOCAL_MODEL` | The model the Local engine loads, as Hugging Face names it: `Qwen/Qwen3.8-27B-FP8` (ADR 0031). The install and `engine local on` write this and every `LLM_LOCAL_` line below; none needs typing by hand. |
| `LLM_LOCAL_REVISION` | The revision the model is pinned at, so every office loads the same files. |
| `LLM_LOCAL_GPU_UUID` | Which card the Local engine uses, by UUID. The model runs on one card and is never split across two. |
| `LLM_LOCAL_GPU_FRACTION` | The share of that card's memory the engine may take. Beside transcription it is what transcription does not need, less the 2 GB or so the engine holds beyond its share (0.64 of a 72 GB card is 46 GB, and the engine holds 48 GB in all); on a card to itself it is 0.92. |
| `LLM_LOCAL_HOST_MEMORY` | What the engine's container may take of the server's own memory while it loads the model (`40G`). |
| `LLM_LOCAL_CARD`, `LLM_LOCAL_CARD_GB`, `LLM_LOCAL_CARD_ALONE` | What the Panel is told so it can say which card the model is on, how large the card is, and whether the model has it to itself. |
| `BACKGROUND_AT_ONCE` | Where the Panel's **Background work at once** setting starts: 4 for a Local engine from v1.269.1 (v1.269.0 worked a number out from the working room). An Admin may change the setting on the Panel; this line is only where it starts. |

### The files beside the keys

All in the install home and all ignored by git, so none of them is ever committed:

| File | What it is |
|---|---|
| `whisperx-service/.env` | The transcription service's own settings, written by `./transcribe install`: the card's UUID (`WHISPERX_GPU_UUID`), the account's numbers (`WHISPERX_UID`, `WHISPERX_GID`) and its two folders under the App data folder (`WHISPERX_MODELS_DIR`, `WHISPERX_STATE_DIR`), which the service refuses to start without. |
| `whisperx-service/secrets/` | The service's tokens file. An install from before v1.273.0 may also hold `hf_token` here, which nothing reads now; "No Hugging Face account is needed" above says how to remove it. |
| `secrets/` | The app's secret files named above. |
| `tls/cert.pem`, `tls/key.pem` | The certificate and its key, the key mode 0600. |
| `tls/self-signed-root.pem`, `tls/self-signed-root.key` | The self-signed root and its key, only when the install made one; the root is what the workstations trust. |
| `ca/office-root.pem` | The office CA root as PEM. |

And under the App data folder, `backup/`, where `./transcribe upgrade` puts the database dump and the configuration copy it takes before every upgrade, and `./transcribe backup-db` puts a dump on demand.

### The hosts the server must reach

At install and upgrade only:

| Host | For |
|---|---|
| `github.com` | the clone and the fetch |
| `ghcr.io` and `pkg-containers.githubusercontent.com` | the app's three prebuilt images |
| `registry-1.docker.io` and `production.cloudflare.docker.com` | the upstream images: the database, the web server, the upload sidecar |
| `huggingface.co` and `*.hf.co` | the models; `*.hf.co` covers the download hosts, which Hugging Face changes without notice |
| `pypi.org`, `files.pythonhosted.org`, `download.pytorch.org`, `deb.debian.org` | only when an image is built on the server rather than pulled |

And when an Admin runs `./transcribe basemap fetch`, at that moment only:

| Host | For |
|---|---|
| `build.protomaps.com` | the street map's builds: a public map of OpenStreetMap data, read in parts |
| `registry-1.docker.io` and `production.cloudflare.docker.com` | Protomaps' cutting tool, an upstream image pulled once |

At run time: your domain controllers on the LAN, the mail relay on `SMTP_PORT` when one is named, the backup store over SFTP when one is named, and the engine's network inside Docker. Nothing phones home, and the app never checks for updates.
