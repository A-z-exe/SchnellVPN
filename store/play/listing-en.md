# SchnellVPN — Google Play listing (English)

## App name
SchnellVPN

## Short description (max 80 chars)
Fast, secure, open-source Xray VPN client with VLESS Reality, VMess & Trojan.

## Full description
SchnellVPN is a free, open-source VPN client powered by Xray-core. It supports VLESS (Reality, WebSocket, gRPC, XHTTP), VMess, Trojan and Shadowsocks subscriptions, plus direct config links and QR import.

Features:
• Real connection check — “Connected” only appears after a real request succeeds through the tunnel
• Mr. Network (🧑‍💻) — the single smart option (on by default): measures every server and joins the fastest; on a drop it automatically fails over to the best replacement and notifies you
• Trader — when Mr. Network is off: connect only to your chosen server, never switch automatically, and after an internet drop or IP change reconnect only to that same server; the built-in kill switch keeps the internet blocked until the config reconnects
• National network detection — shows status and guidance; Mr. Network prefers compatible configs (XHTTP/CDN, relay/domain fronting) when needed, finds a working path first, then picks the config
• Multiple independent profiles, each with its own servers
• Split tunneling — choose apps that bypass the VPN
• Hotspot sharing via a local proxy (no root)
• Auto-connect on boot, disconnect on screen lock
• Offline QR scanning (no Google Play Services required)
• Persian, English and German interface with dark and light themes

Privacy:
No account, no email, no ads, no analytics. The app does not collect browsing history, DNS queries or tunnel traffic. Each install sends a random installation ID, platform, app version and language to the project's notice server so it can receive announcements; the app works normally if the server is unreachable. Read the full policy at https://a-z-exe.github.io/SchnellVPN/privacy.html

SchnellVPN is open source under the MIT License. The Play build updates through Google Play and does not sell subscriptions inside the app.

## What's new (1.8.8)
• Fixed Windows connecting with XHTTP+XMUX and Reality configs under severe filtering: blocked foreign probes no longer stop the connection, and "Connected" is shown only after real data flows
• Resilient DNS bootstrap and startup, cached subscriptions/notices, and parallel probes for faster connecting
• Support for reinstalling the refreshed build from the update notice, keeping all 1.8.7 improvements (snow theme through January 31, National Network, Trader kill switch)

## What's new (1.8.7)
• New Year theme with gentle snowfall inside the app and a New Year greeting (paused when the app is in the background, near-zero idle cost)
• Removed the offline emergency config; when filtering is detected, the app first finds a working path to the international internet through a real connectivity test and only then selects the config
• Stronger Mr. Network bootstrap: compatible exits (XHTTP/CDN, Reality, domain fronting) are tried first with verified data flow before "Connected" is shown
• Kept: "Trader" with kill switch, national-network guidance, unified protocols and near-zero idle CPU/battery

## What's new (1.8.6)
• “Clear Internet” is now “Trader”, with a kill switch: if the protocol fails, internet stays blocked until the config reconnects so your real IP is never exposed
• Automatic national-network detection with status and guidance; Mr. Network prefers compatible configs (XHTTP/CDN, relay/domain fronting)
• Unified protocol view for Reality, XHTTP/CDN and Hysteria2; automatic protocol selection only in Mr. Network
• Kept: Speed Test, moment-only animations and near-zero idle CPU/battery

## What's new (1.8.5)
• Smart Connect fully merged into Mr. Network: one option (on by default) that measures every server and joins the fastest; on a drop it automatically fails over to the best alternative and notifies you. Users who had Smart Connect on keep the same behavior
• Mr. Network symbol (🧑‍💻) in the Home and Servers headers; the accent ring stays lit while Mr. Network is on
• Moment-only animations: the connection ring spins only while connecting and gives one short pulse on disconnect — an idle screen costs ~0% CPU/battery
• Kept: speed optimization (direct Iranian/local-site traffic), the Speed Test button and all 1.8.4 security improvements

## What's new (1.8.4)
• Speed optimization (on by default): Iranian and local-network websites open directly without detouring through the VPN, so pages load faster and more VPN bandwidth is free
• New Speed Test button: measures real ping, selects and recommends the best server, and shows the approximate download speed
• Lighter and faster: removed continuous background/ring animations that kept the CPU/GPU busy while idle, so the app uses far less battery
• Security hardening: stored profiles/subscription links are encrypted (DPAPI/authenticated encryption on desktop, Android Keystore AES-GCM on Android)
• Updates require a trusted HTTPS GitHub link and a valid SHA-256 checksum
• Android encryption now uses fast Keystore-wrapped AES-GCM (fixes lag on profile refresh/ping) and HTTP subscription links work again
• Desktop in-app subscription checkout fixed: billing Worker requests now send the SchnellVPN User-Agent, so plan loading and invoice creation no longer fail with HTTP 403
• Fixed Windows in-app update: it now picks the portable app instead of the NSIS Setup installer
• Fixed Xray 26.12 startup: Windows/Linux configs now use the new flat outbound format (VLESS, VMess, Trojan, Shadowsocks)
• Accurate usage reporting (hev counter with Xray stats fallback)
• Real Delay measurement for smart server selection and connection instead of TCP ping
• Info-only account entries (info.*) are never pinged or connected and both stay after subscription refresh
• New Windows installer (Setup.exe) with shortcuts and uninstaller; it closes old running copies before updating
• Fixed in-app update installing: Windows update helper no longer exits silently
• Fixed fake ~4 ms latency after connecting and instant live re-ping

## Category
Tools / Utilities

## Contact
Email: amirHosseinzarei.org@gmail.com
Website: https://a-z-exe.github.io/SchnellVPN/
Privacy policy: https://a-z-exe.github.io/SchnellVPN/privacy.html
Source code: https://github.com/A-z-exe/SchnellVPN
