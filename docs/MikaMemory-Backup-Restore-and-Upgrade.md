# Back up, restore, or upgrade MikaMemory

Back up MikaMemory's **data folder**, not just the program. A new copy of the program can be installed from a release; your archives, instructions and access settings can't.

| Installation | Folder to back up |
| --- | --- |
| Windows Setup, default location | `C:\Program Files\MikaMemory\Data` |
| macOS app | `~/MikaMemory` in your home folder, not `/Applications/MikaMemory.app` |

If you chose a different Windows install location, look for `Data` next to `MikaMemory.exe`. The data folder contains `Databases` (Memory, Skills, TDX and the shared instruction catalog), settings, and local authentication data. PromptLog uses Memory's database. The whole folder matters: copying only the module databases won't preserve your tool instructions, settings, or access.

Files in separately configured Library and Workspace folders, separately configured data sources, and the Cloudflare Tunnel configuration are **not** included unless they actually live inside the folder being copied. Back those up separately as appropriate. Store backups privately: they can contain conversations, documents and authentication state.

## Back up

1. In Control Center, choose **Stop all** and confirm the modules are stopped. Close the Control Center browser tab. Closing the tab alone does **not** stop MikaMemory.
2. Stop the local Control Center web process before taking a full folder copy. For a standard installation, run the matching command below. If you installed elsewhere, adjust the application path.

   **Windows (PowerShell):**

   ```powershell
   Set-Location 'C:\Program Files\MikaMemory\App'
   $env:MIKAMEMORY_PACKAGED_STATE = 'C:\Program Files\MikaMemory\Data'
   try { & '..\Python\python.exe' -B -m ControlCenter web-stop }
   finally { Remove-Item Env:MIKAMEMORY_PACKAGED_STATE }
   ```

   **Mac (Terminal):**

   ```sh
   bash "/Applications/MikaMemory.app/Contents/Resources/start-lab.sh" --stop
   ```

3. Copy the complete data folder to a new, dated backup folder outside the installation. Keep its folder structure intact; don't cherry-pick SQLite files or delete their sidecar files. Check that the copied `Databases` folder includes the archives you use and `Instructions.sqlite3`, and that the copied folder contains `settings.json`.
4. Reopen MikaMemory and start the modules you use. Keep the backup somewhere separate from the machine or drive if it is your only recovery copy.

## Restore

1. Have the matching installer handy. Stop the services and the Control Center web process as above before changing files. If recovering onto a fresh machine, install the matching app first and leave it stopped.
2. Keep the **data folder itself** in place. Move everything inside it into a new, empty holding folder outside the installation. Then copy the **contents** of your backup's data folder into the now-empty original folder. Don't add another nested `Data` or `MikaMemory` folder, and don't merge two sets of files. This also keeps the permissions Setup assigned to the original Windows `Data` folder. Windows may ask for administrator approval for file changes under Program Files.
3. Open MikaMemory. In each module's Settings, check that the expected database is selected. Open a known Memory record, check a Skills document and a TDX task if you use them, and confirm any edited instructions are still present. Start the services and try an authenticated read from your MCP client. If a folder moved or this is a different machine, review any absolute Library or Workspace paths and reconnect clients where necessary.
4. Keep both the original backup and the folder you set aside until those checks pass. If they fail, stop the app again and move the restored contents aside and put the set-aside contents back. Don't change the backup.

## Upgrade without losing a way back

1. Read the target release notes for migration steps and make the backup above. Keep the previous installer with it.
2. On Windows, run the new Setup for the same installation location. On Mac, replace **MikaMemory.app** in Applications without moving or replacing **`~/MikaMemory`**. Do not copy a blank `Databases` folder over existing archives. If moving from a pre-1.0 or otherwise different data layout, follow that release's migration instructions instead of assuming the folders are interchangeable.
3. Open Control Center and repeat the restore checks. A successful launch does not prove that the correct archive was selected or that your remote assistant can sign in.
4. If you need to roll back after a release migrated a database, stop the new version, keep its data folder aside, reinstall the previous program, then restore its **pre-upgrade backup**. Don't open newer data in an older program unless its release notes explicitly document compatibility.

