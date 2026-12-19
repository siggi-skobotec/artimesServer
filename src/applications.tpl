<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
% if view != 'fragment':
  % rebase('layout.tpl', role='admin', active='/applications', title='Anwendungen', script='/applications.js' if view == 'overview' else None)
% end
% states = dict(ready=('HEALTHY','✓ Betriebsbereit'),not_ready=('FAILED','✕ Nicht betriebsbereit'),unknown=('UNKNOWN','? Unbekannt'),initializing=('system','◷ Initialisierung'),maintenance=('system','◷ Wartungsmodus'),disabled=('UNKNOWN','– Deaktiviert'))
% levels = dict(warning=('WARNING','⚠ Warnung'),error=('FAILED','✕ Fehler'),fatal=('FAILED','✕ Fatal'),info=('system','Info'))
% names = dict(nextcloud='Nextcloud', office='Collabora Online', backupserver='BackupServer', mariadb='MariaDB', redis='Redis', dumps='Datenbanksicherungen', history='Backupverlauf', catalog='Anwendung hinzufügen')
% labels = dict(cloud='Nextcloud', db='MariaDB', redis='Redis', office='Office-Server', integration='Integration', cron='Hintergrundaufgaben', data='Datenverzeichnis', public='HTTPS vom Server aus', office_public='Office über HTTPS', redis_write='Redis-Schreibtest', size='Physischer Datenbestand', logs='Nextcloud-Protokoll', db_logs='MariaDB-Protokoll', db_size='Datenbankgröße', db_stats='MariaDB-Statistik', redis_stats='Redis-Statistik', engine='Docker Engine', capacity='Backupdatenträger', repository='Repository')
% descriptions = dict(nextcloud='Dateien, Kalender, Kontakte und Zusammenarbeit', office='Gemeinsame Dokumentenbearbeitung', backupserver='Automatische Datensicherung · Restic')
% icons = dict(nextcloud='cloud',office='office',backupserver='archive')
% if view in ('overview','fragment'):
  % totals = {s:sum(a['counts'][s] for a in apps.values()) for s in ('warning','error','fatal')}
  <section class="app-heading">
    <div class="panel-head">
      <div>
        <h1>Anwendungen</h1>
        <p class="title-note">{{len(apps)}} installiert
        % for state,text in [('ready','betriebsbereit'),('not_ready','nicht betriebsbereit'),('maintenance','in Wartung'),('initializing','in Einrichtung'),('unknown','unbekannt'),('disabled','deaktiviert')]:
          % n = sum(a['operational_state']==state for a in apps.values())
          % if n or state=='ready':
            · <span class="{{states[state][0]}}">{{n}} {{text}}</span>
          % end
        % end
        % for key,label in [('warning','Warnung'),('error','Fehler'),('fatal','Fatal')]:
          % if totals[key]:
            · <span class="{{levels[key][0]}}">{{totals[key]}} {{'Warnungen' if key=='warning' and totals[key]!=1 else label}}</span>
          % end
        % end
        </p>
      </div>
      <a class="refresh" href="/applications/catalog">＋ Anwendung hinzufügen</a>
    </div>
    <p id="refresh-error" role="alert" hidden>Aktualisierung fehlgeschlagen. Angaben möglicherweise veraltet.</p>
  </section>
  % for key,app in apps.items():
    % rows,m = app['components'],app['metrics']
    % color,state = states[app['operational_state']]
    <section class="app-card">
      <div class="panel-head">
        <div class="line">
          <svg class="ico app-icon" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#{{icons[key]}}"></use></svg>
          <div><h2>{{app['display_name']}}</h2><small>{{descriptions[key]}}</small></div>
        </div>
        <strong class="{{color}}">{{state}}</strong>
      </div>
      % if key != 'backupserver':
        <div class="service-list">
          % for code,success in ([('cloud','Anwendung erreichbar'),('db','Datenbankzugriff erfolgreich'),('redis','PING erfolgreich')] if key=='nextcloud' else [('office','Discovery und Capabilities gültig'),('integration','WOPI-Konfiguration geprüft')]):
            % row = rows[code]
            % if code=='redis' and row['state']=='ready':
              % row = rows['redis_write']
              % success = 'Schreib- und Lesetest erfolgreich'
            % end
            % condition = app['operational_state'] if app['operational_state'] in ('maintenance','disabled','initializing') else row['state']
            <div><b class="{{states[condition][0]}}">{{states[condition][1][0]}}</b> <strong>{{labels[code]}}</strong>
              <small>{{success if condition=='ready' else states[condition][1][2:]}}</small>
            </div>
          % end
        </div>
        % if key=='nextcloud':
          % logs=rows['logs']['metrics']
          <div class="facts">
            <div><small>Nextcloud-Datenbestand · physisch</small><strong data-quantity>{{size(rows['size']['metrics'].get('physical_bytes'))}}</strong></div>
            <div><small>Relevante Fehler (24 h){{' · Teilauswertung' if logs.get('limited') else ''}}</small><strong data-quantity>{{logs.get('errors_24h','–')}}</strong></div>
          </div>
        % end
      % else:
        % latest = m.get('current_run') or (m.get('history') or [{}])[-1]
        % disk = rows['capacity']['metrics']
        <div class="facts">
          <div><small>Letztes erfolgreiches Backup</small><strong><time>{{m.get('success') or ''}}</time></strong></div>
          <div><small>Gesicherter Bestand</small><strong data-quantity>{{size(m.get('bytes'))}}</strong></div>
          <div><small>Neu gespeichert</small><strong data-quantity>{{size(latest.get('data_added_packed'))}}</strong></div>
          <div><small>{{'Läuft' if m.get('current_run') else 'Backupdauer'}}</small><strong><span data-seconds>{{latest.get('duration_seconds','–')}}</span> / <span data-seconds>{{latest.get('interval_seconds') or '–'}}</span></strong></div>
        </div>
        % if disk.get('total_bytes') and not rows['capacity'].get('stale'):
          % used,total = disk['used_bytes'],disk['total_bytes']
          <div>
            <div class="panel-head"><strong>Backupdatenträger</strong><span data-quantity>{{round(100*used/total,1)}} % belegt</span></div>
            <progress aria-label="Backupdatenträger" max="{{total}}" value="{{used}}"></progress>
            <div class="panel-head"><small><span data-quantity>{{size(used)}}</span> von <span data-quantity>{{size(total)}}</span> belegt</small><small data-quantity>{{size(disk['free_bytes'])}} frei</small></div>
          </div>
        % end
      % end
      % if app.get('dependency'):
        % blocked = app['dependency']['components']
        <p class="diagnosis {{states[app['operational_state']][0]}}">
          Office benötigt <a href="/applications/nextcloud">Nextcloud</a>.
          % if blocked:
            Folgende Prüfungen sind offen oder fehlgeschlagen · {{', '.join(labels[k] for k in blocked)}}
          % else:
            Nextcloud meldet einen Fehler.
          % end
        </p>
      % end
      % for event in app['diagnostics']:
        % if event['active']:
          <p class="diagnosis {{levels[event['severity']][0]}}"><b>{{levels[event['severity']][1]}}</b> · {{event['message']}}</p>
        % end
      % end
      <div class="panel-head app-footer">
        % if key=='backupserver':
          <small>Nächste Sicherung ·
            % if m.get('next'):
              <time>{{m['next']}}</time>
            % else:
              Kein Termin
            % end
          </small>
        % else:
          <small>Letzte Prüfung · <time>{{app['checked_at']}}</time></small>
        % end
        <div class="line"><a href="/applications/{{key}}">Details ›</a>
          <a href="/applications/{{key}}/config"><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#gear"></use></svg> Konfiguration</a>
        </div>
      </div>
    </section>
  % end
  <section class="compact"><div class="panel-head"><small class="{{states[engine][0]}}">Docker Engine · {{states[engine][1]}}</small><a href="/docker">Technische Docker-Details ›</a></div></section>
% else:
  <section>
    <div class="panel-head"><h1>{{names[view]}}</h1><a href="/applications">Zur Anwendungsübersicht</a></div>
    % if view=='catalog':
      % for key in ('nextcloud','backupserver'):
        % if key not in apps:
          <a href="/applications/{{key}}/config">{{names[key]}} einrichten{{' · einschließlich Collabora Online' if key=='nextcloud' else ''}}</a>
        % end
      % end
      % if 'nextcloud' in apps and 'backupserver' in apps:
        <p>Alle verfügbaren Anwendungen sind installiert.</p>
      % end
    % end
  </section>
  % key = {'redis':'nextcloud','mariadb':'nextcloud','history':'backupserver','dumps':'backupserver'}.get(view,view)
  % if key in apps:
    % app=apps[key]
    % m=app['metrics']
    <section>
      % detail_state = app['operational_state']
      % if view in ('mariadb','redis') and detail_state in ('ready','not_ready','unknown'):
        % checks = ('db',) if view == 'mariadb' else ('redis','redis_write')
        % values = [app['components'][k]['state'] for k in checks]
        % detail_state = next((v for v in ('not_ready','initializing','unknown') if v in values), 'ready')
      % end
      <div class="panel-head"><strong class="{{states[detail_state][0]}}">{{states[detail_state][1]}}</strong><a href="/applications/{{key}}/config">Konfiguration</a></div>
      <div class="line">
        % for link in dict(nextcloud=['nextcloud','mariadb','redis'],backupserver=['backupserver','history','dumps'],office=[])[key]:
          % if link != view:
            <a href="/applications/{{link}}">{{names[link]}} ›</a>
          % end
        % end
      </div>
      % if view not in ('mariadb','redis'):
        <small>Zuletzt erfolgreich · <time>{{app['last_success'] or ''}}</time></small>
      % end
      % if key=='office':
        <p>Die Prüfung umfasst die Endpunkte und die WOPI-Konfiguration. Dokumentbearbeitung und Rückkanal sind nicht verifiziert.</p>
      % end
      % if view=='mariadb':
        <p>Daten- und Indexgrößen sind Schätzungen für das Anwendungsschema. Zählerdifferenzen beziehen sich auf die letzte Messung.</p>
      % end
      % if view=='nextcloud':
        <p>Der physische Datenbestand umfasst auch Versionen, Papierkorb und Cache. Die HTTPS-Prüfung aus dem Servernetz bestätigt keine externe Erreichbarkeit.</p>
      % end
      % if app.get('dependency'):
        % blocked = app['dependency']['components']
        <p class="diagnosis {{states[app['operational_state']][0]}}">
          Office benötigt <a href="/applications/nextcloud">Nextcloud</a>.
          % if blocked:
            Folgende Prüfungen sind offen oder fehlgeschlagen · {{', '.join(labels[k] for k in blocked)}}
          % else:
            Nextcloud meldet einen Fehler.
          % end
        </p>
      % end
      % for event in app['diagnostics']:
        % if view in ('mariadb','redis') and not event['component'].startswith('db' if view == 'mariadb' else 'redis'):
          % continue
        % end
        <div><b class="{{levels[event['severity']][0] if event['active'] else 'UNKNOWN'}}">{{'Aktiv' if event['active'] else 'Behoben'}} · {{event['code']}}</b> · {{event['message']}}
          <br><small><time>{{event['first_seen']}}</time> – <time>{{event['resolved_at'] or event['last_seen']}}</time> · {{event['occurrences']}} Beobachtungen</small></div>
      % end
    </section>
    % for code,row in app['components'].items():
      % target = 'mariadb' if code.startswith('db') else 'redis' if code.startswith('redis') else key
      % if target != view:
        % continue
      % end
      <section>
        <div class="panel-head"><h2>{{labels[code]}}</h2><span class="{{states[row['state']][0]}}">{{states[row['state']][1]}}</span></div>
        <small><time>{{row.get('checked_at','')}}</time> · {{'Veraltet' if row.get('stale') else 'Prüfdauer'}} · <span data-quantity>{{row.get('latency_ms','–')}}</span> ms</small>
        <dl>
          % for field,val in row['metrics'].items():
            % for k,v in (val.items() if isinstance(val,dict) else [(field,val)]):
              <div><dt>{{field+' · ' if isinstance(val,dict) else ''}}{{k}}</dt>
              % if field=='lastcron' and v:
                <dd><time>{{v}}</time></dd>
              % elif v is None:
                <dd>Nicht verfügbar</dd>
              % elif field in ('estimated_bytes','largest'):
                <dd><span data-quantity>{{round(v/1000000,3)}}</span> MB</dd>
              % elif field.endswith('_bytes') or field in ('used_memory','used_memory_peak','maxmemory'):
                <dd data-quantity>{{size(int(v))}}</dd>
              % elif isinstance(v,bool):
                <dd>{{'Ja' if v else 'Nein'}}</dd>
              % elif isinstance(v,list):
                <dd>{{', '.join(v)}}</dd>
              % else:
                <dd data-quantity>{{v if v is not None else 'Nicht verfügbar'}}</dd>
              % end
              </div>
            % end
          % end
        </dl>
      </section>
    % end
    % if view=='backupserver':
      <section><h2>Repository-Prüfung</h2>
        <p>Letzte vollständige Prüfung · <time>{{m.get('checked') or ''}}</time></p>
        % if m.get('integrity'):
          <p>{{m['integrity']['status']}} · <span data-seconds>{{m['integrity'].get('duration_seconds')}}</span></p>
        % end
        <p>Die Integritätsprüfung ersetzt keinen Wiederherstellungstest.</p>
      </section>
    % end
    % if view=='dumps':
      <section><h2>MariaDB</h2>
        <p>Letzter Versuch · <time>{{m.get('dump_attempt') or ''}}</time> · Letzter Erfolg · <time>{{m.get('dump_success') or ''}}</time></p>
        % dump=m.get('dump_metrics') or {}
        % if dump:
          <p>{{dump['database']}} · <span data-seconds>{{dump.get('duration_seconds')}}</span> · <span data-quantity>{{size(dump.get('raw_bytes'))}}</span> SQL · <span data-quantity>{{size(dump.get('compressed_bytes'))}}</span> komprimiert</p>
          <p>Rückgabecodes · Export {{dump.get('sql_exit','–')}} · Kompression {{dump.get('compression_exit','–')}} · Archivprüfung {{dump.get('archive_exit','–')}}</p>
          <p>{{'Datei lokal gespeichert' if dump['published'] else 'Keine bestätigte Datei'}} · {{dump.get('retained','–')}} lokale Stände nach Aufbewahrungsregeln</p>
        % end
        % for db in m.get('databases') or []:
          <p>{{db['name']}} · <time>{{db['time']}}</time> · <span data-quantity>{{size(db['size'])}}</span> im letzten erfolgreichen Backup</p>
        % end
        <a href="/applications/nextcloud/config">Dumps und Zeitplan</a>
      </section>
    % end
    % if view in ('history','backupserver'):
      <section><h2>Sicherungsversuche</h2>
        <small>Linien bei 75 % und 100 % des damaligen Intervalls. Durchsatz in MB/s, logisch verarbeitet und neu komprimiert. Keine Messung der Laufwerksgeschwindigkeit.</small>
        % for run in reversed(m.get('history') or []):
          <details>
            <summary><time>{{run['started']}}</time> · {{dict(success='Erfolgreich',partial='Unvollständig',failed='Fehler',interrupted='Unterbrochen').get(run['status'],'–')}} · <span data-seconds>{{run.get('duration_seconds')}}</span> / <span data-seconds>{{run.get('interval_seconds') or '–'}}</span></summary>
            % if run.get('interval_seconds') and run.get('duration_seconds') is not None:
              % ratio=run['duration_seconds']/run['interval_seconds']
              <svg class="parts budget" viewBox="0 0 125 10" preserveAspectRatio="none" aria-label="Zeitbudget"><rect width="{{min(125,ratio*100)}}" height="10" class="{{'excess' if ratio>1 else 'slow' if ratio>=.75 else 'used'}}"></rect><path d="M75 0V10M100 0V10"></path></svg>
            % end
            <p>Ende · <time>{{run.get('ended') or ''}}</time> · {{run.get('reason') or '–'}}</p>
            <p>Logisch · <span data-quantity>{{run.get('logical_MB_s','–')}}</span> MB/s · Neu · <span data-quantity>{{run.get('packed_MB_s','–')}}</span> MB/s</p>
            <p>Geplant · <time>{{run.get('planned') or ''}}</time> · Versuch {{run['id'] if 'id' in run else '–'}}</p>
            <p>Verarbeitet · <span data-quantity>{{size(run.get('total_bytes_processed'))}}</span> · Neu gespeichert · <span data-quantity>{{size(run.get('data_added_packed'))}}</span></p>
            <p>Dateien · <span data-quantity>{{run.get('total_files_processed','–')}}</span> · Neu · <span data-quantity>{{run.get('files_new','–')}}</span> · Geändert · <span data-quantity>{{run.get('files_changed','–')}}</span></p>
            <p>Laufwerke einschließlich anderer Prozesse · Gelesen <span data-quantity>{{run.get('read_MB_s','–')}}</span> MB/s · Geschrieben <span data-quantity>{{run.get('write_MB_s','–')}}</span> MB/s</p>
            % if run.get('missed'):
              <p class="WARNING">Geplanter Folgetermin übersprungen.</p>
            % end
            <p>Stand · {{run.get('snapshot_id','–')}} · Rückgabecode {{run.get('exit_code','–')}}</p>
            % for field,value in (run.get('resources') or {}).items():
              <small>{{field.upper()}} Ø <span data-quantity>{{value['mean']}} %</span> · Spitze <span data-quantity>{{value['max']}} %</span></small>
            % end
          </details>
        % end
        % if not m.get('history'):
          <p>Noch keine protokollierten Sicherungsversuche.</p>
        % end
      </section>
    % end
  % elif view!='catalog':
    <p>Diese Anwendung ist nicht installiert.</p>
  % end
% end
