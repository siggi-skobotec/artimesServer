<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Docker · ArtimesServer</title>
  <link rel="stylesheet" href="/style.css">
  % if confidential:
    <script defer src="/private.js"></script>
  % end
</head>
<body>
<header><div class="wrap"><b>Artimes<span>Server</span></b>
  <div class="line"><a href="/storage">Speicher verwalten</a><a href="/">Zur Übersicht</a></div>
</div></header>
<main class="wrap storage">
  <div class="intro"><h1>Docker</h1><a href="/docker">Status aktualisieren ↻</a></div>
  % if message:
    <p role="alert">{{message}}</p>
  % end
  % if confidential:
    <section>
      <details id="private" open hidden>
        <summary>Vertraulicher Installationsreport · 60 Sekunden sichtbar</summary>
        <pre class="scroll">{{confidential}}</pre>
      </details>
    </section>
  % end
  % if data:
    % if data['error']:
      <p role="alert">{{data['error']}}</p>
    % end
    <section>
      <div class="line"><strong>Docker Engine</strong>
        <b class="badge {{'HEALTHY' if data['active'] else 'UNKNOWN'}}">{{'Aktiv' if data['active'] else 'Inaktiv' if data['installed'] else 'Nicht installiert'}}</b>
      </div>
      <dl>
        <div><dt>Speicherpool</dt><dd>{{data.get('pool','Keiner')}}</dd></div>
        <div><dt>Frei</dt><dd>{{size(data.get('free'))}}</dd></div>
        <div><dt>Laufende Container</dt><dd>{{data.get('count',0)}}</dd></div>
        <div><dt>Installierte Pakete</dt><dd>{{sum(bool(p['record'].get('installed')) for p in data['packages'])}}</dd></div>
      </dl>
      <details><summary>Technische Details</summary>
        <p>{{data['version']}} · {{data['compose']}} · {{size(data['ram'])}} RAM · {{size(data.get('available'))}} verfügbar</p>
        % if data.get('root'):
          <p>Pool belegt · {{size(data['used'])}}</p>
          <pre class="scroll">{{data.get('storage','')}}</pre>
          % for folder in ('engine','containerd','applications'):
            <p>{{data['root']}}/{{folder}}</p>
          % end
        % end
      </details>
    </section>
    % for item in data['packages']:
      % spec,record,cfg = item['spec'],item['record'],item['config']
      <section>
        <div class="line"><strong>{{spec['name']}}</strong>
          <b class="badge">{{record.get('state','Nicht installiert')}}</b>
        </div>
        <p>{{spec['description']}}</p>
        % if record.get('error'):
          <p role="alert">
            % if record.get('step'):
              <strong>Letzter Schritt · {{record['step']}}</strong><br>
            % end
            {{item.get('setup_error') or record['error']}}
          </p>
        % end
        % if record.get('warning'):
          <p role="alert">{{record['warning']}}</p>
        % end
        % if record.get('dump_error'):
          <p role="alert">{{record['dump_error']}}</p>
        % end
        % if record.get('operation') and data['running']:
          <p role="status">{{record.get('step') or 'Auftrag wird vorbereitet'}} · Status aktualisieren, um den Fortschritt zu prüfen.</p>
        % end
        % if record.get('url') and record.get('installed'):
          <a href="{{record['url']}}" target="_blank" rel="noopener">Anwendung öffnen ↗</a>
        % end
        % if record.get('state') == 'Erstinstallation ausstehend':
          <p>Den Einrichtungsschutz mit dem Benutzer setup und dem Passwort im vertraulichen Report öffnen. Danach das eigene Nextcloud-Administratorkonto anlegen.</p>
        % end
        % if record.get('update'):
          <p>Aktualisierung verfügbar</p>
        % end
        % if data.get('root') and not data['running']:
          <!-- No arbitrary commands, container names or local paths are submitted. -->
          <form method="post" action="/docker" class="confirm">
            <input type="hidden" name="csrf" value="{{csrf}}">
            <input type="hidden" name="package" value="{{spec['id']}}">
            <input type="hidden" name="instance" value="{{record.get('instance','')}}">
            % if not record.get('retained'):
              <label>DNS-Name für Nextcloud · lokal zum Beispiel cloud.home.arpa
                <input name="domain" value="cloud.home.arpa" required maxlength="253">
              </label>
              <p>Für den LAN-Betrieb den Namen im lokalen DNS auf diesen Server richten und dem Caddy-Stammzertifikat auf den Geräten vertrauen. Für eine öffentliche Domain muss Port 443 erreichbar sein.</p>
            % end
            <label>ArtimesServer-Passwort für admin
              <input type="password" name="password" autocomplete="current-password" required maxlength="256">
            </label>
            <div class="line">
              % if not record.get('installed'):
                <button name="action" value="install">Installation bestätigen</button>
              % else:
                % for action,title in [('start','Starten'),('stop','Stoppen'),('restart','Neu starten'),('check','Updates suchen'),('update','Aktualisieren'),('dump','Datenbank sichern')]:
                  <button name="action" value="{{action}}">{{title}}</button>
                % end
              % end
              % if record.get('interrupted'):
                <button name="action" value="recover">Wiederherstellung prüfen</button>
              % end
            </div>
            % if record.get('retained'):
              <details><summary>Technische Zugangsdaten / vertrauliche Informationen</summary>
                <p>Admin-Passwort oben erneut eingeben. Den Report sicher aufbewahren.</p>
                <button name="action" value="reveal">60 Sekunden anzeigen</button>
                <button name="action" value="report">Vertraulichen Report herunterladen</button>
              </details>
            % end
            <details><summary>{{'Automatische Updates' if record.get('installed') else 'Zeitplan nach Installation'}} · {{'um '+str(cfg['hour'])+' Uhr' if cfg['automatic'] else 'Updates aus'}}</summary>
              <label><input type="checkbox" name="automatic" value="yes" {{'checked' if cfg['automatic'] else ''}}> Automatisch aktualisieren</label>
              <label><input type="checkbox" name="scheduled" value="yes" {{'checked' if cfg['scheduled'] else ''}}> Datenbank automatisch sichern</label>
              <div class="grid">
                % for key,title in [('hour','Wartungsstunde'),('interval','Sicherungsintervall in Stunden'),('level','Zstd-Stufe'),('threads','Zstd-Threads'),('keep','Wiederherstellungspunkte')]:
                  <label>{{title}}<input type="number" name="{{key}}" value="{{cfg[key]}}"></label>
                % end
              </div>
              <button name="action" value="configure">Zeitplan speichern</button>
            </details>
            % if record.get('retained'):
              <details><summary>Deinstallation</summary>
                <button name="action" value="remove">Anwendung entfernen, Daten behalten</button>
                <details><summary>Auch alle Paketdaten löschen</summary>
                  <p role="alert">Unwiderruflich. Alle Dateien, Konten, Datenbanken, Secrets, Sicherungen und Snapshots dieses Pakets gehen verloren.</p>
                  <label>Zur Bestätigung LÖSCHEN {{spec['id']}} eingeben<input name="confirm" autocomplete="off"></label>
                  <button class="danger" name="action" value="purge">Paket und Daten endgültig löschen</button>
                </details>
              </details>
            % end
          </form>
        % end
        % if record.get('retained') or record.get('events'):
        <details><summary>Datenbanksicherungen · {{'aktiv' if cfg['scheduled'] and record.get('desired') and record.get('configured') else 'inaktiv'}} · alle {{cfg['interval']}} Stunden</summary>
          <p>Letzter Versuch · {{record.get('attempt','—')}}<br>Letzter Erfolg · {{record.get('success','—')}}<br>Nächster Termin · {{item.get('next','—')}}</p>
          <p>{{len(item.get('dumps',[]))}} Sicherungen · {{size(item.get('bytes',0))}} · 6 aktuelle, 7 tägliche, 4 wöchentliche und 6 monatliche Stände</p>
          % for dump in item.get('dumps',[]):
            <p>{{dump['time']}} · {{size(dump['size'])}} · {{dump['status']}}</p>
          % end
        </details>
        <details><summary>Container und Ressourcen</summary>
          <p>Wiederherstellungspunkte · {{size(item.get('snapshot_bytes'))}} vor Berücksichtigung geteilter Blöcke</p>
          % for c in item.get('containers',[]):
            <p><b>{{c['Service']}}</b> · {{c['State']}} · {{c['Health'] or 'Kein Healthcheck'}} · {{c.get('restarts',0)}} Neustarts<br>{{c['Image']}} · {{c.get('resources','')}}</p>
            % if 'exit_code' in c:
              <p>Beendet am {{c['finished']}} · Container-Exit-Code {{c['exit_code']}}
                % if c['oom']:
                  <strong> · Wegen Arbeitsspeichermangel beendet</strong>
                % end
              </p>
            % end
            % if c['State'] == 'restarting' or c.get('restarts', 0) >= 3:
              <p role="alert">Mehrfache Neustarts. Container und Protokoll prüfen.</p>
            % end
            % for version in item.get('deployment',{}).get('versions',{}).get(c['Service'],[]):
              <p>{{version}}</p>
            % end
          % end
          % if item.get('external'):
            <p>Weitere Container, einschließlich möglicher ExApps · {{', '.join(item['external'])}}</p>
          % end
          % if item.get('exapps') or item.get('external_volumes'):
            <p>AppAPI-Kandidaten · {{', '.join(item['exapps'])}}</p>
            <p>Separat zu sichernde Volumes · {{', '.join(item['external_volumes'])}}</p>
          % end
        </details>
        <details><summary>Protokoll</summary>
          % for date,step in reversed(record.get('events',[])):
            <p>{{date}} · {{step}}</p>
          % end
          % for line in item.get('logs',[]):
            <p>{{line}}</p>
          % end
        </details>
        % end
      </section>
    % end
  % end
</main>
</body>
</html>
