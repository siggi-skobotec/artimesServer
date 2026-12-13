<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ArtimesServer · Speicherverwaltung</title>
  <link rel="stylesheet" href="/style.css">
</head>
<body>
<header>
  <div class="wrap">
    <b><i>▥</i> Artimes<span>Server</span></b>
    <a href="/">Zur Übersicht</a>
  </div>
</header>
<main class="wrap storage">
  <div class="intro">
    <div>
      <small>ADMIN · BTRFS</small>
      <h1>Speicherverwaltung</h1>
    </div>
    <a href="/storage">Status aktualisieren ↻</a>
  </div>
  % if message:
    <p role="alert">{{message}}</p>
  % end
  % if data:
    % if data.get('scan_error'):
      <p role="alert">Geräteprüfung fehlgeschlagen. {{data['scan_error']}}</p>
    % end
    <!-- A failed job stays visible across browser and service restarts. -->
    % job = data['job']
    % if job:
      <section>
        <div class="line">
          <strong>{{'Wartungsmodus aktiv' if data['maintenance'] else 'Auftrag abgebrochen' if job['state'] == 'CANCELLED' else 'Letzter Auftrag'}}</strong>
          <b class="badge">{{job['state']}}</b>
        </div>
        <p>{{'Ergebnis' if job['state'] == 'CANCELLED' else 'Letzter erfolgreicher Schritt'}} · {{job['last'] or 'Noch keiner'}}</p>
        % if job['error'] and not data['running']:
          % steps = [label for stamp,phase,label in job['log'] if phase != 'ERROR']
          % if steps:
            <p>Fehler beim Schritt · {{steps[-1]}}</p>
          % end
          <p role="alert">{{job['error']}}</p>
        % end
        % if data['maintenance'] and not data['running']:
          % for pool in job['pools']:
            <p><b>{{pool['name']}} · {{pool['mode']}}</b> · {{', '.join(m['path'] for m in pool['members'])}} (laut Auftrag)</p>
          % end
          <p>Der Auftrag ist angehalten. Fortsetzen prüft die vorhandenen Dateisysteme und richtet fehlende Mounts ein. Es wird weder neu partitioniert noch formatiert.</p>
          <form method="post" action="/storage">
            <input type="hidden" name="csrf" value="{{csrf}}">
            <input type="hidden" name="checkpoint" value="{{data['checkpoint']}}">
            <label>ArtimesServer-Passwort für admin
              <input type="password" name="password" autocomplete="current-password" maxlength="256" required>
            </label>
            <button type="submit" name="action" value="resume">Prüfen und fortsetzen</button>
          </form>
          <p>Serverprotokoll für die Fehlersuche <code>sudo journalctl -u artimes-rctrl -n 50</code></p>
          <details>
            <summary>Auftrag abbrechen und Wartungsmodus beenden</summary>
            <p>Nur möglich, solange kein neuer Verbund aktiv oder dauerhaft eingetragen ist. Bereits erfolgte Änderungen bleiben bestehen. Gestoppte Dienste bleiben aus.</p>
            <form method="post" action="/storage">
              <input type="hidden" name="csrf" value="{{csrf}}">
              <input type="hidden" name="checkpoint" value="{{data['checkpoint']}}">
              <label><input type="checkbox" name="cancel_confirm" value="yes" required> Auftrag aufgeben. Bereits gelöschte Daten werden nicht wiederhergestellt.</label>
              <label>ArtimesServer-Passwort für admin
                <input type="password" name="password" autocomplete="current-password" maxlength="256" required>
              </label>
              <button type="submit" class="danger" name="action" value="cancel">Abbrechen und Wartung beenden</button>
            </form>
          </details>
        % end
        <details>
          <summary>Protokoll · {{job['id']}}</summary>
          % for stamp,phase,text in job['log']:
            <p>{{phase}} · {{text}}</p>
          % end
        </details>
      </section>
    % end

    <!-- Existing pools are immutable in this phase and never enter the editor. -->
    % assigned = {key for pool in data['pools'] for key in pool['devices']}
    % for pool in data['pools']:
      <section>
        <div class="line">
          <strong>{{pool['name']}} · {{pool['mode']}}</strong>
          <b class="badge">{{pool['state']}}</b>
        </div>
        <p>{{pool['filesystem']}} · {{pool['uuid']}}</p>
        <p>{{size(pool['gross'])}} brutto · ca. {{size(pool['net'])}} netto</p>
        % for member in pool['members']:
          <!-- Older pool records have no connection. Prefer a unique live
               match so moving a disk to another enclosure is reflected. -->
          % matches = [d for d in data['disks'] if d['key'] == member['key']]
          <p>{{disk_caption(matches[0] if len(matches) == 1 else member)}} · {{member['identity']}}</p>
        % end
        % for flag,path in pool['mounts'].items():
          <p>{{flag}} · {{path}}</p>
        % end
      </section>
    % end

    % if not data['maintenance'] and not data.get('scan_error') and preview:
      <!-- Only a one-time reference, never a command or device path, is posted. -->
      <section class="confirm">
        <h2>Ausführungsplan prüfen</h2>
        <p role="alert">{{preview['warning']}}</p>
        <p>Während der Einrichtung werden betroffene Dienste angehalten. Prüfen Sie Ihre Datensicherung.</p>
        % for pool in preview['pools']:
          <h2>{{pool['name']}} · Btrfs {{pool['mode']}}</h2>
          % if pool['mode'] == 'RAID0':
            <p role="alert">RAID0 ist nicht redundant. Ein Laufwerksausfall gefährdet alle Daten.</p>
          % end
          <p>{{size(pool['gross'])}} brutto · ca. {{size(pool['net'])}} netto vor Metadaten und Reserven</p>
          % for member in pool['members']:
            <p>
              <b>{{member['path']}} · {{disk_caption(member)}}</b> · {{size(member['size'])}}
              % if member['serial'] and member['serial'] != member['identity']:
                · Seriennummer {{member['serial']}}
              % end
              · Kennung {{member['identity']}}
            </p>
            % if member['mounts']:
              <p>Wird ausgehängt · {{', '.join(member['mounts'])}}</p>
            % end
          % end
          % for flag,path in pool['mounts'].items():
            <p>{{flag}} · @{{flag.lower()}} → {{path}}</p>
          % end
        % end
        <form method="post" action="/storage">
          <input type="hidden" name="csrf" value="{{csrf}}">
          <input type="hidden" name="token" value="{{preview['token']}}">
          <label><input type="checkbox" name="loss" value="yes" required> Ich bestätige den vollständigen Datenverlust auf den aufgeführten Datenträgern.</label>
          <label>ArtimesServer-Passwort für admin
            <input type="password" name="password" autocomplete="current-password" maxlength="256" required>
          </label>
          <div class="line">
            <button type="submit" class="danger" name="action" value="apply">Datenträger löschen und Verbünde erstellen</button>
            <button type="submit" class="hide-disk" name="action" value="back" formnovalidate>Zurück zum Entwurf</button>
          </div>
        </form>
      </section>
    % elif not data['maintenance'] and not data.get('scan_error'):
      <h2>Neue Verbünde planen</h2>
      <p>Der Entwurf ändert keine Datenträger. Bestehende Verbünde bleiben erhalten.</p>
      <form method="post" action="/storage">
        <input type="hidden" name="csrf" value="{{csrf}}">
        <input type="hidden" name="count" value="{{len(draft)}}">
        % for i,row in enumerate(draft):
          <section>
            <div class="line">
              <strong>Verbund {{i+1}}</strong>
              <button class="hide-disk" name="action" value="remove-{{i}}">Entwurf entfernen</button>
            </div>
            <div class="grid">
              <label>Name
                <input name="name-{{i}}" value="{{row.get('name','')}}" maxlength="255" placeholder="z. B. disk1">
              </label>
              <label>Redundanz
                <select name="mode-{{i}}">
                  <option value="">Automatisch · SINGLE oder RAID1</option>
                  % for mode in modes:
                    <option value="{{mode}}" {{'selected' if row.get('mode') == mode else ''}}>{{mode}}{{' · nicht redundant' if mode in ('SINGLE','RAID0') else ''}}</option>
                  % end
                </select>
              </label>
            </div>
            <div class="line">
              % for flag in flags:
                <label><input type="checkbox" name="flags-{{i}}" value="{{flag}}" {{'checked' if flag in row.get('flags',[]) else ''}}> {{flag}}</label>
              % end
            </div>
            <p>Alle Zwecke teilen sich den verfügbaren Platz.</p>
            % for disk in data['disks']:
              % reason = 'Bereits zugeordnet' if disk['key'] in assigned else disk['blocked']
              <label class="device">
                <input type="checkbox" name="devices-{{i}}" value="{{disk['key']}}" {{'disabled' if reason else ''}} {{'checked' if disk['key'] in row.get('devices',[]) else ''}}>
                {{disk['path']}} · {{disk_caption(disk)}} · {{size(disk['size'])}} · {{disk['identity']}}
                % if reason:
                  <b class="badge system">{{'SYSTEM · geschützt' if disk['system'] else reason}}</b>
                % end
              </label>
            % end
          </section>
        % end
        <div class="line">
          <button name="action" value="preview">Plan prüfen</button>
          <button class="hide-disk" name="action" value="add">+ Verbund hinzufügen</button>
        </div>
      </form>
    % end
  % end
</main>
</body>
</html>
