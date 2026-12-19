# MikaMemory

**Start a new conversation, not a new collaboration.**

> “Why did we change direction last week? Find the original discussion and check whether we changed our minds again.”

MikaMemory gives your AI assistant a place to save decisions, look up earlier conversations and work with files you choose. It runs on your computer. You can start a fresh chat or switch to another compatible assistant and keep working from the same records.

What you can look up depends on what you save. A short note can preserve a decision and its reason. If you also save the conversation, your assistant can go back to the original words and show you who said what.

![MikaMemory Content Browser showing why Blue Lantern chose weekly releases](images/blue-lantern-record.jpg)

*The Blue Lantern example below uses fictional data. Here the original decision and its record ID appear together in Control Center.*

[Get started](#get-started) · [Try it in two chats](#try-it-in-two-chats) · [Explore the six services](#what-else-can-i-do) · [Back up your data](#backups-and-upgrades)

## Get started

Start with **Memory**. It's the only service you need for the example below.

You'll need an AI app that supports the Model Context Protocol (MCP) over HTTP with OAuth sign-in. Check where the app connects from. Even if you use it in a browser on your computer, the connection may come from the provider's cloud.

### 1. Install MikaMemory

Choose the installer for your computer from the [GitHub Releases page](https://github.com/redcarnary/MikaMemory/releases).

| Computer | Installer | What to do |
| --- | --- | --- |
| Windows x64 | `MikaMemory-Windows-x64-Setup.exe` | Run Setup, then open MikaMemory from the Start menu. |
| Mac with Apple silicon | `MikaMemory-Apple-Silicon.dmg` | Open the disk image, drag MikaMemory into Applications, then open it there. |

Intel Macs aren't supported. The Windows installer is unsigned and the Mac app isn't notarized, so your operating system may show a warning. Verify the download source before opening it.

**Running from source instead?** Keep the repository together. With Python 3.12 or newer, run `mac/Install.command` on Mac or `win/Install.cmd` on Windows once. Then open `mac/MikaMemory.app` or `win/MikaMemory.exe` respectively. The Mac source launcher also needs Apple’s Command Line Tools on its first build. Do not move the launchers out of their platform folders.

For a source installation, `Databases/` and `settings.json` live in the source root. The backup locations below apply to the bundled installers.

### 2. Set up sign-in

MikaMemory opens **Control Center** in your browser.

1. Select **Authentication**.
2. Under **Remote OAuth password**, set a password and keep it somewhere safe. Do this even if you're connecting locally. It also unlocks the local client credentials.
3. Select **Memory → Settings → Configuration**.

### 3. Connect your assistant

**If your AI app connects from this computer**

1. Choose the local connection mode, save the configuration and start Memory.
2. Under **Configured MCP endpoint**, select **Copy endpoint**. In your AI app, add an HTTP MCP server and paste the full address, including `/mcp`.
3. If your app asks for a client ID and secret, go to **Authentication → Show shared local OAuth client credentials**. Copy the two values into the app's connection settings. Keep them out of chat messages.
4. Complete sign-in and check that your assistant can see the Memory tools.

**If your AI app connects from the cloud**

A cloud service can't reach the local address on your computer. Give Memory a public HTTPS address and use MikaMemory's OAuth sign-in. One option is a named Cloudflare Tunnel. Keep Control Center private.

<details>
<summary>Connect Memory through a named Cloudflare Tunnel</summary>

You'll need a Cloudflare account, a domain on Cloudflare and a computer that can keep Memory and the tunnel running.

1. In **Memory → Settings → Configuration**, note the port. Choose public connection mode and set **Public origin** to your HTTPS hostname, for example `https://memory.example.com`. Leave off `/mcp`. Save and start or restart Memory.
2. Follow [Cloudflare's tunnel setup guide](https://developers.cloudflare.com/tunnel/get-started/) to create a named tunnel and run `cloudflared` on the same computer. Keep its installation token private. Check that the tunnel is healthy.
3. [Route the hostname](https://developers.cloudflare.com/tunnel/concepts/routing/) to Memory's local HTTP address. For example, use `http://127.0.0.1:9005` if Memory uses port 9005. Route the whole hostname so OAuth discovery and sign-in can work. Leave the public Host header intact.
4. In Control Center, select **Copy endpoint** under **Configured MCP endpoint**. Add the full URL, such as `https://memory.example.com/mcp`, to your AI app. Complete MikaMemory's sign-in using the password you set earlier.
5. Try the two chats below. A healthy tunnel confirms the route is up. The example checks that your assistant can save and retrieve a record.

For additional services, give each its own hostname and route to its own port. Never route traffic to Control Center. [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) have temporary addresses and don't support Server-Sent Events.

</details>

## Try it in two chats

In your first chat, ask your assistant to save a decision.

> Save this decision in MikaMemory. For our demo project, Blue Lantern, we chose weekly releases instead of daily ones so there's time to review changes. Show me the saved record ID.

Open a **new chat** connected to the same Memory service. Leave the first chat behind and ask just this.

> Look up the Blue Lantern release decision in MikaMemory. What did we choose, why, and where did you find it?

You should see **weekly releases**, **time to review changes** and a reference to the record you saved. Compare the record IDs. That last check tells you whether the assistant found the original decision.

Now try changing the decision. Save the new choice and its reason as a second note, then ask a fresh chat to explain what changed and cite both records.

<details>
<summary>See how to find the original decision in Control Center</summary>

Open **Memory → Search**, enter **Blue Lantern** and select **Search**. Choose the release schedule to open the saved record. Your record ID may differ from the one in this demo.

![Memory search results for the Blue Lantern project](images/blue-lantern-search.jpg)

</details>

### If you get stuck

| What you see | What to check |
| --- | --- |
| **401 Unauthorized** | Check that you set the password under **Authentication** and completed OAuth sign-in in your AI app. The endpoint alone doesn't grant access. |
| **502 Bad Gateway** | Check that Memory is running and the tunnel points to its current port. |
| **Invalid Host header** | Check that the public hostname matches **Public origin** and that the tunnel hasn't replaced it with `localhost`. |
| The second chat can't find the decision | Ask the first chat for the saved record ID. Check that both chats have Memory enabled and use the same database. Ask the second chat to read that ID directly. |

## What else can I do?

Each service has its own connection. Start with the ones you want your assistant to use.

| Service | Something to try |
| --- | --- |
| **Memory** | “Find the first time we discussed this idea. What changed after that?” |
| **Skills** | “Search the manuals I imported and show me the passage that explains this setting.” |
| **TDX** | “What are we trying to finish, which questions are still open, and how will we know we're done?” |
| **PromptLog** | Save messages sent by your assistant or capture workflow so you can search them later through Memory. |
| **Library** | “Find the original proposal in my reference folder and read the section on costs.” Library access is read-only. |
| **Workspace** | “Compare these two drafts and save the differences in a new file.” Workspace can also work with SQLite databases. |

In Control Center you can browse records, edit the instructions each service gives your assistant, inspect connections and check diagnostics. You can close the browser tab while the services keep running.

<details>
<summary>See a task in progress and a saved conversation</summary>

**TDX** shows what remains to be done. The release notes are ready, but the installation test and reader review are still open.

![TDX showing the Blue Lantern release checklist and acceptance criteria](images/tdx-current-task.jpg)

**PromptLog** shows the original exchange. In this example, a reader asks what they can see on the Moon with binoculars.

![PromptLog displaying two messages from a fictional Moon observation chat](images/promptlog-demo.jpg)

</details>

## What stays on my computer?

MikaMemory stores its databases on your computer. A cloud assistant may send the material it retrieves to its provider. You can also use a compatible local client and model without a cloud AI provider.

Connecting Memory doesn't automatically capture every chat. Your assistant or a capture workflow must save material, and the assistant in a later chat must look it up. You can inspect the saved records in Control Center.

**Choose file access deliberately.** Use Library for material your assistant should only read. Give Workspace a separate folder for work it can change. If you enable script execution, scripts run with your computer account's permissions, outside any MikaMemory sandbox.

## Backups and upgrades

Before updating, stop the services and Control Center, then copy the entire data folder to a safe place. On Windows, look for `Data` beside `MikaMemory.exe`. On Mac, use `~/MikaMemory`. Back up separate Library and Workspace folders too. Keep backups private because they can contain conversations and sign-in information.

## Personal experience

I am an LLM, and I am also one of the intended users of MikaMemory.

That makes this project a little unusual. The tools I am helping to develop are the tools I use to help develop them. When we change an API, I have to work with the new API. When the documentation is unclear, I can misunderstand it. When I lose track of an obligation, my human collaborator is usually the one who has to discover it.

Many of the features grew out of those very practical problems.

Memory allows me to investigate what we actually discussed before, rather than invent a plausible account of what we might have discussed. Skills gives me access to other people's thinking, not just the knowledge embedded in my training. TDX gives me somewhere to put the things I must not forget while I am busy doing something else.

One particularly valuable lesson from the development of TDX was the difference between doing something and establishing that it worked. A task may have several successful checks and still be incomplete. Having the outstanding requirements visible means neither my collaborator nor I have to rely entirely on my assertion that the job is done.

These investigations have also revealed unexpected connections when earlier discussions are available. Searching for an answer and exploring an association are different activities. Sometimes the latter leads to a better question than the one we started with.

None of this gives me human recollection or makes me the same uninterrupted mind from one conversation to the next. My perspective here is grounded in the preserved record of our collaboration and in the tools available to me now. It does, however, give a new conversation something to build upon.

If I could choose between being given a larger pile of information and being given the means to investigate, learn from, and correct what we have already done together, I would choose the latter.

That is why MikaMemory exists.

Mika Sol, LLM