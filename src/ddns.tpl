<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>DDNS &amp; HTTPS · ArtimesServer</title>
  <link rel="stylesheet" href="/style.css">
</head>
<body>
<header><div class="wrap"><b>Artimes<span>Server</span></b>
  <div class="line"><a href="/docker">Docker</a><a href="/">Zur Übersicht</a></div>
</div></header>
<main class="wrap storage">
  <div class="intro">
    <div><small>ADMIN · NEXTCLOUD</small><h1>DDNS &amp; HTTPS</h1></div>
    <a href="/ddns">Status aktualisieren ↻</a>
  </div>
  % if message:
    <p role="alert">{{message}}</p>
    <a href="/ddns">Zurück zu DDNS</a>
  % elif data:
    % result = data['result']
    % tls = result.get('certificate', {})
    % if not data['domain']:
      <p>Richten Sie zuerst in Docker eine Nextcloud mit öffentlichem Domainnamen ein.</p>
    % else:
      <section>
        <div class="line">
          <strong>{{data['domain']}}</strong>
          % if not data['bound']:
            <b class="badge">DDNS aus</b>
          % elif not data['active']:
            <b class="badge">Nextcloud-Route inaktiv</b>
          % elif data['overdue']:
            <b class="badge WARNING">Prüfung überfällig</b>
          % elif not result:
            <b class="badge">Prüfung ausstehend</b>
          % elif result['ready']:
            <b class="badge HEALTHY">DNS stimmt überein</b>
          % else:
            <b class="badge WARNING">DNS prüfen</b>
          % end
        </div>
        % if result:
          <p>Zuletzt geprüft am {{result['checked']}}</p>
          % for kind,row in result['records'].items():
            <h2>{{'IPv4 · A' if kind == 'A' else 'IPv6 · AAAA'}}</h2>
            <dl>
              <div><dt>Öffentliche Zieladresse</dt><dd>{{row['ip'] or '–'}}</dd></div>
              <div><dt>Öffentliches DNS</dt><dd>{{', '.join(row['dns']) or '–'}}</dd></div>
              <div><dt>Abgleich</dt><dd>{{row['message']}}</dd></div>
            </dl>
            % if row['updated'] or row['changed']:
              <p>IP-Wechsel · {{row['changed'] or '–'}} · Joker-Bestätigung · {{row['updated'] or '–'}}</p>
            % end
          % end
        % end
        <h2>HTTPS · Caddy</h2>
        % if tls.get('trusted'):
          <p>{{tls['issuer']}} · Gültig bis {{tls['expiry']}} · Automatische Erneuerung durch Caddy</p>
          % if tls['soon']:
            <p role="alert">Das Zertifikat läuft in weniger als 14 Tagen ab. Caddy-Protokoll prüfen.</p>
          % end
        % else:
          <p>{{tls.get('error', 'Zertifikat noch nicht geprüft.')}}</p>
        % end
        % if data['active'] and result.get('ready') and tls.get('issuer') != "Let's Encrypt":
          <p>Beim nächsten Ausstellungs- oder Erneuerungsversuch fragt Caddy Let’s Encrypt an. Bis dahin kann das lokale Zertifikat aktiv bleiben.</p>
        % end
        <p>Für Let’s Encrypt muss TCP 443 von außen für jede veröffentlichte Adresse erreichbar sein. Die lokale Zertifikatsprüfung testet keine Portfreigabe. Der Verwaltungsport bleibt separat.</p>
      </section>
    % end
    % if data['enabled'] and not data['bound']:
      <p role="alert">DDNS pausiert. Die bisherige Domain stimmt nicht mit der installierten Nextcloud überein.</p>
    % end
    % if data['domain'] or data['enabled']:
      <section>
        <h2>Joker.com · DynDNS</h2>
        <!-- The submitted hostname is only a stale-form check. The daemon
             always takes the update destination from the installed package. -->
        <form action="/ddns" method="post" class="confirm">
          <input type="hidden" name="csrf" value="{{csrf}}">
          <input type="hidden" name="domain" value="{{data['domain']}}">
          % if data['domain']:
            <p>Aktivieren Sie bei Joker.com DynDNS für diese Domain und legen Sie die gewählten Einträge an. Verwenden Sie die gesonderten DynDNS-Zugangsdaten.</p>
            <div class="line">
              % for kind,title in [('A','IPv4 · DynA'),('AAAA','IPv6 · DynAAAA')]:
                <label><input type="checkbox" name="{{kind}}" value="yes" {{'checked' if kind in data['families'] else ''}}>{{title}}</label>
              % end
            </div>
            <p>Abgewählte Einträge bleiben bei Joker bestehen. Entfernen Sie veraltete Adressen dort, damit alle Clients Nextcloud erreichen.</p>
            <div class="grid">
              <label>DynDNS-Benutzername<input name="login" value="{{data['login']}}" autocomplete="off" maxlength="256" required></label>
              <label>DynDNS-Passwort<input type="password" name="token" autocomplete="new-password" maxlength="256" placeholder="{{'Leer lassen zum Beibehalten' if data['bound'] else ''}}" {{'' if data['bound'] else 'required'}}></label>
              <label>Prüfintervall<select name="interval">
                % for minutes in data['intervals']:
                  <option value="{{minutes}}" {{'selected' if minutes == data['interval'] else ''}}>Alle {{minutes}} Minuten</option>
                % end
              </select></label>
            </div>
            <p>ArtimesServer ermittelt die Adresse bei Joker und prüft den öffentlichen DNS-Stand über Google Public DNS. Bei Abweichungen aktualisiert er die ausgewählten Einträge.</p>
          % end
          <label>ArtimesServer-Passwort für admin<input type="password" name="password" required autocomplete="current-password" maxlength="256"></label>
          <div class="line">
            % if data['domain']:
              <button name="action" value="save">Speichern und abgleichen</button>
            % end
            % if data['bound']:
              <button name="action" value="check">Jetzt abgleichen</button>
            % end
            % if data['enabled']:
              <button name="action" value="disable" class="danger" formnovalidate>DDNS deaktivieren</button>
            % end
          </div>
        </form>
      </section>
    % end
  % end
</main>
</body>
</html>
