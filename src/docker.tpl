<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
% section = get("section", "all")
% titles = dict(technical="Technische Docker-Details", nextcloud="Nextcloud", office="Office", backupserver="BackupServer", all="Anwendungen")
% rebase('layout.tpl', role='admin', active='/applications', title=titles[section], script='/private.js' if confidential else None)
<section>
  <div class="panel-head"><h1>{{titles[section]}}</h1><a href="/applications">Zur Anwendungsübersicht</a></div>
  % if section == "office":
    <p>Collabora Online wird zusammen mit Nextcloud installiert und aktualisiert. Start, Stopp und Updates betreffen beide Anwendungen.</p>
    <a href="/applications/nextcloud/config">Gemeinsame Konfiguration öffnen</a>
  % else:
    <a href="{{'/docker' if section == 'technical' else '/applications/'+section+'/config'}}">Status aktualisieren</a>
  % end
</section>
  % if message:
    <p role="alert">{{message}}</p>
  % end
  % if confidential:
    <section class="private-report">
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
    % if section in ("technical","all"):
    <section>
      <div class="line"><h2><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#cube"></use></svg>Docker Engine</h2>
        <b class="badge {{'HEALTHY' if data['active'] else 'UNKNOWN'}}">{{'Aktiv' if data['active'] else 'Inaktiv' if data['installed'] else 'Nicht installiert'}}</b>
      </div>
      <dl>
        <div><dt>Speicherpool</dt><dd>{{data.get('pool','Keiner')}}</dd></div>
        <div><dt>Frei</dt><dd><span data-quantity>{{size(data.get('free'))}}</span></dd></div>
        <div><dt>Laufende Container</dt><dd>{{data.get('count',0)}}</dd></div>
        <div><dt>Installierte Pakete</dt><dd>{{sum(bool(p['record'].get('installed')) for p in data['packages']) + bool(data.get('backup', {}).get('record', {}).get('installed'))}}</dd></div>
      </dl>
      <details><summary>Technische Details</summary>
        <p>{{data['version']}} · {{data['compose']}} · <span data-quantity>{{size(data['ram'])}}</span> RAM · <span data-quantity>{{size(data.get('available'))}}</span> verfügbar</p>
        % if data.get('root'):
          <p>Pool belegt · <span data-quantity>{{size(data['used'])}}</span></p>
          <pre class="scroll">{{data.get('storage','')}}</pre>
          % for folder in ('engine','containerd','applications'):
            <p>{{data['root']}}/{{folder}}</p>
          % end
        % end
      </details>
    </section>
    % end
    % if section in ("backupserver","all") and data.get('backup'):
      <!-- Restic runs only during a job. A stopped service is normal here. -->
      % backup = data['backup']
      % job, schedule = backup['record'], backup['schedule']
      % if job.get('installed'):
        <section class="compact" aria-label="Letzte Sicherung">
          <div class="line">
            <svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#shield"></use></svg>
            <strong>Letzte Sicherung</strong>
            <span><time>{{job.get('success', 'Noch keine')}}</time></span>
          </div>
        </section>
      % end
      <section>
        <div class="line"><h2><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#shield"></use></svg>DATA-Sicherung · Restic</h2>
          <b class="badge">{{job.get('state', 'Nicht eingerichtet')}}</b>
        </div>
        <p>Alle Dateien aus DATA werden verschlüsselt und versioniert. Die Sicherung behält 7 tägliche, 4 wöchentliche und 12 monatliche Stände. Ältere Stände werden automatisch aufgeräumt.</p>
        <p>Für Nextcloud wird bei jedem Lauf die MariaDB-Datenbank als SQL-Dump mitgesichert. Nextcloud-Dateien auf DOCKER benötigen eine eigene Sicherung.</p>
        <dl>
          <div><dt>DATA-Quellen</dt><dd>{{', '.join(backup['sources']) or 'Keine'}}</dd></div>
          % if job.get('installed'):
            <div><dt>BACKUP-Ziel</dt><dd>{{job['name']}}</dd></div>
            <div><dt>Gesicherte Dateien</dt><dd><span data-quantity>{{job.get('files', '–')}}</span> · <span data-quantity>{{size(job.get('bytes'))}}</span></dd></div>
            % for db in job.get('databases', []):
              <div><dt>Letzter gesicherter SQL-Dump · {{db['name']}}</dt><dd><span data-quantity>{{size(db['size'])}}</span> · <time>{{db['time']}}</time></dd></div>
            % end
          % end
        </dl>
        % if job.get('step'):
          <p>Letzter Schritt · {{job['step']}}</p>
        % end
        % if job.get('error'):
          <p role="alert">{{job['error']}}</p>
        % end
        % if job.get('installed'):
          <details>
            <summary>Sicherungsstände ({{len(job.get('versions', []))}})</summary>
            <p>{{job['path']}} · Letzte vollständige Prüfung <time>{{job.get('checked','noch ausstehend')}}</time></p>
            % for version in reversed(job.get('versions', [])):
              <p><time>{{version['time']}}</time> · <code>{{version['id']}}</code> · {{'DATA + SQL-Dump' if version.get('sql') else 'Nur DATA'}}</p>
            % end
          </details>
        % end
        % if not backup['sources'] or not backup['targets']:
          <p>Ein DATA-Pool und ein separater Pool mit ausschließlich BACKUP werden benötigt.</p>
        % elif data.get('root') and not data['running']:
          <form method="post" action="/docker" class="confirm">
            <input type="hidden" name="csrf" value="{{csrf}}">
            <input type="hidden" name="package" value="restic">
            % if not job.get('installed'):
              <label>BACKUP-Ziel
                <select name="target" required>
                  % for uuid, name in backup['targets']:
                    <option value="{{uuid}}">{{name}}</option>
                  % end
                </select>
              </label>
              <p>Bewahren Sie das Backup-Passwort außerhalb dieses Servers auf. Ohne Passwort ist die Wiederherstellung auf einem anderen Gerät unmöglich.</p>
              <div class="grid">
                % for field,title in [('passphrase','Neues Backup-Passwort (16–128 Zeichen)'),('repeat','Backup-Passwort wiederholen')]:
                  <label>{{title}}<input type="password" name="{{field}}" autocomplete="new-password" minlength="16" maxlength="128" required></label>
                % end
              </div>
            % end
            <div class="grid">
              <label>Automatisch sichern
                <select name="interval">
                  % for hours in backup['intervals']:
                    % title = {0:'Nur manuell',1:'Stündlich',24:'Täglich'}.get(hours, 'Alle '+str(hours)+' Stunden')
                    <option value="{{hours}}" {{'selected' if hours == schedule['interval'] else ''}}>{{title}}</option>
                  % end
                </select>
              </label>
              <label>Startzeit am Server<input type="time" name="start" value="{{schedule['start']}}" required></label>
            </div>
            <label>ArtimesServer-Passwort für admin<input type="password" name="password" autocomplete="current-password" maxlength="256" required></label>
            <div class="line">
              % if job.get('installed'):
                <button name="action" value="backup_config">Zeitplan speichern</button>
                <button name="action" value="backup_now">Jetzt sichern</button>
                <button name="action" value="backup_check">Sicherung prüfen</button>
              % else:
                <button name="action" value="backup_init">Einrichten und jetzt sichern</button>
              % end
            </div>
          </form>
        % end
      </section>
    % end
    % for item in data['packages']:
      % if section not in ("technical","nextcloud","all"):
        % continue
      % end
      % spec,record,cfg = item['spec'],item['record'],item['config']
      <section>
        <div class="line"><h2><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#cube"></use></svg>{{spec['name']}}</h2>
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
        % if record.get('repair_warning') and record.get('operation') != 'repair':
          <p role="alert">{{record['repair_warning']}}</p>
        % end
        % if record.get('dump_error'):
          <p role="alert">{{record['dump_error']}}</p>
        % end
        % if record.get('operation') and data['running']:
          <p role="status">{{record.get('step') or 'Auftrag wird vorbereitet'}} · Status aktualisieren, um den Fortschritt zu prüfen.</p>
        % end
        % setup_pending = record.get('state') == 'Erstinstallation ausstehend'
        % if section != "technical":
        % if setup_pending:
          <!-- Explain the proxy prompt before the browser opens it. The
               secret itself stays behind the existing authenticated form. -->
          <aside class="setup-guide">
            <h2>Nextcloud zum ersten Mal öffnen</h2>
            <p>Der Browser fragt zuerst nach dem Zugang zur Einrichtung. Dieser Schutz verhindert, dass jemand anderes das erste Administratorkonto anlegt.</p>
            <ol>
              <li>Rufen Sie am Server mit <code>sudo artimesctl applications setup</code> das Einrichtungspasswort ab.</li>
              <li>Öffnen Sie Nextcloud in einem privaten Browserfenster und geben Sie im Anmeldefenster den Benutzernamen <strong>setup</strong> und das kopierte Passwort ein.</li>
              <li>Legen Sie anschließend im Nextcloud-Assistenten Ihr eigenes Administratorkonto an.</li>
              <li>Schließen Sie nach der Einrichtung alle privaten Fenster. Melden Sie sich im normalen Fenster mit Ihrem Nextcloud-Konto an. Speichern Sie den technischen Zugang <strong>setup</strong> nicht im Browser.</li>
            </ol>
            % if record.get('url') and record.get('installed'):
              <a href="{{record['url']}}" target="_blank" rel="noopener">Nextcloud-Einrichtung starten</a>
            % end
          </aside>
        % elif record.get('url') and record.get('installed'):
          <a href="{{record['url']}}" target="_blank" rel="noopener">Anwendung öffnen</a>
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
              <p>Beim ersten Öffnen fragt der Browser nach dem Benutzernamen <strong>setup</strong> und einem automatisch erzeugten Passwort. Rufen Sie es am Server mit <code>sudo artimesctl applications setup</code> ab.</p>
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
              <details {{'open' if setup_pending else ''}}><summary>Technische Zugangsdaten / vertrauliche Informationen</summary>
                <p>Der Report enthält keine Passwörter. Das Einrichtungspasswort erhalten Sie am Server mit <code>sudo artimesctl applications setup</code>.</p>
                <button name="action" value="reveal">60 Sekunden anzeigen</button>
                <button name="action" value="report">Vertraulichen Report herunterladen</button>
              </details>
            % end
            <details><summary><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#time"></use></svg>{{'Automatische Updates' if record.get('installed') else 'Zeitplan nach Installation'}} · {{'um '+str(cfg['hour'])+' Uhr' if cfg['automatic'] else 'Updates aus'}}</summary>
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
        % end
        % if record.get('retained') or record.get('events'):
        <details><summary><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#disk"></use></svg>Datenbanksicherungen · {{'aktiv' if cfg['scheduled'] and record.get('desired') and record.get('configured') else 'inaktiv'}} · alle {{cfg['interval']}} Stunden</summary>
          <p>Letzter Versuch · <time>{{record.get('attempt','—')}}</time><br>Letzter Erfolg · <time>{{record.get('success','—')}}</time><br>Nächster Termin (Serverzeit) · {{item.get('next','—')}}</p>
          <p><span data-quantity>{{len(item.get('dumps',[]))}}</span> Sicherungen · <span data-quantity>{{size(item.get('bytes',0))}}</span> · 6 aktuelle, 7 tägliche, 4 wöchentliche und 6 monatliche Stände</p>
          % for dump in item.get('dumps',[]):
            <p><time>{{dump['time']}}</time> · <span data-quantity>{{size(dump['size'])}}</span> · {{dump['status']}}</p>
          % end
        </details>
        % if section in ("technical","all"):
        <details><summary><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#cube"></use></svg>Container und Ressourcen</summary>
          <p>Wiederherstellungspunkte · <span data-quantity>{{size(item.get('snapshot_bytes'))}}</span> vor Berücksichtigung geteilter Blöcke</p>
          % for c in item.get('containers',[]):
            <p><b>{{c['Service']}}</b> · {{c['State']}} · {{c['Health'] or 'Kein Healthcheck'}} · <span data-quantity>{{c.get('restarts',0)}}</span> Neustarts<br>{{c['Image']}} · <span data-quantity>{{c.get('resources','')}}</span></p>
            % if 'exit_code' in c:
              <p>Beendet am <time>{{c['finished']}}</time> · Container-Exit-Code {{c['exit_code']}}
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
        <details><summary><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#log"></use></svg>Protokoll</summary>
          % for date,step in reversed(record.get('events',[])):
            <p><time>{{date}}</time> · {{step}}</p>
          % end
          % for line in item.get('logs',[]):
            <p>{{line}}</p>
          % end
        </details>
        % end
        % end
      </section>
    % end
  % end
