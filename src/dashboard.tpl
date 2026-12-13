<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
<!doctype html>
<html lang="de">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>ArtimesServer · {{problem[1] if problem else ('Übersicht' if role else 'Anmeldung')}}</title>
    <link rel="stylesheet" href="/style.css">
    % if role and report and not problem:
      <script defer src="/usage.js"></script>
    % end
  </head>
  <body>

    <!-- Both forms use a session token, including the anonymous login form. -->
    <header>
      <div class="wrap">
        <b><i>▥</i> Artimes<span>Server</span></b>
        % if role:
          <form action="/logout" method="post">
            <input type="hidden" name="csrf" value="{{csrf}}">
            <small>{{role.upper()}}</small> <button>Abmelden</button>
          </form>
        % elif problem:
          <small>HTTP {{problem[0]}}</small>
        % else:
          <small>ANMELDUNG</small>
        % end
      </div>
    </header>
    <main class="wrap">
      % if message and not problem:
        <p role="alert">{{message}}</p>
      % end

      % if problem:
        <!-- Recovery must work even when no session could be established. -->
        <section class="login">
          <small>FEHLER {{problem[0]}}</small>
          <h1>{{problem[1]}}</h1>
          <p>{{message}}</p>
          <a href="/login">Zur Anmeldung</a>
        </section>
      % elif not role:
        <section class="login">
          <small>ARTIMESSERVER · 0.1</small>
          <h1>Anmelden</h1>
          <p>Öffnen Sie die Systemübersicht mit Ihrem lokalen Konto.</p>
          <form action="/login" method="post">
            <input type="hidden" name="csrf" value="{{csrf}}">
            <label>Benutzername<input name="name" autocomplete="username" required autofocus maxlength="32">
            </label>
            <label>Passwort<input type="password" name="password" autocomplete="current-password" maxlength="256" required>
            </label>
            <button>Zur Übersicht →</button>
          </form>
        </section>

      % elif report:
        <!-- The user summary already excludes device identifiers and host details. -->
        % admin = role == 'admin'
        % states = [d['health']['state'] for d in report['disks']] if admin else report['states']
        % issues = report['issues'] if admin else report['incomplete']
        % urgent = sum(s in ('WARNING','FAILED','CRITICAL') for s in states)
        % unknown = states.count('UNKNOWN')
        % unavailable = states.count('SMART_UNAVAILABLE')
        % root = report['root']
        <div class="intro">
          <div>
            <small>SYSTEMÜBERSICHT · LESEZUGRIFF</small>
            <h1>{{report['host'] if admin else 'Mein Server'}}</h1>
            <p>Stand {{report['timestamp']}} · UTC</p>
          </div>
          <div class="line">
            % if admin:
              <a href="/storage">Speicher verwalten</a>
              <a href="/docker">Docker</a>
              <a href="/ddns">DDNS &amp; HTTPS</a>
            % end
            <a href="/">Aktualisieren ↻</a>
          </div>
        </div>
        % if urgent:
          <p role="alert">{{urgent}} Laufwerk(e) mit Warnung oder Fehler. Datensicherung und Zustand prüfen.</p>
        % end
        % if report['hidden_alarms']:
          <p role="alert">Warnung bei ausgeblendeten Laufwerken ({{report['hidden_alarms']}}). Bitte in der Admin-Ansicht prüfen.</p>
        % end

        <!-- Common overview for both roles. Missing values remain distinct from zero. -->
        <div class="grid">
          <section>
            <small>VERWALTUNG</small>
            <h2>Erreichbar</h2>Version {{report['version']}} · {{report['revision'][:12]}}</section>
          <section>
            <small>SYSTEMDATEISYSTEM</small>
            <h2>{{size(root['free'])}} frei</h2>
            <progress aria-label="Systembelegung" max="{{root['size'] or 1}}" value="{{root['used']}}">
            </progress>
            {{size(root['used'])}} belegt von {{size(root['size'])}}</section>
          <section>
            <small>LAUFWERKE</small>
            <h2>{{len(states)}} sichtbar</h2>
            {{urgent}} Warnungen
            % if unavailable:
              · {{unavailable}} ohne SMART
            % end
          </section>
        </div>
        <!-- Both roles see only host-wide totals. The charts start empty. -->
        <div class="grid usage">
          % for key,title in [('cpu','CPU-Auslastung'),('ram','RAM-Auslastung')]:
            <section id="usage-{{key}}">
              <div class="line">
                <h2>{{title}}</h2>
                <strong>–</strong>
              </div>
              <div class="usage-detail">Messung startet …</div>
              <svg viewBox="0 0 300 60" preserveAspectRatio="none" aria-hidden="true"></svg>
              <div class="line usage-axis"><span>Vor 60 s</span><span>Jetzt</span></div>
            </section>
          % end
        </div>
        <noscript>Für die Live-Auslastung bitte JavaScript aktivieren.</noscript>
        % if admin:

          <!-- Only the administrator receives the full inventory tree. -->
          <section>
            <h2>Hardware &amp; Betriebssystem</h2>
            <dl>
              % for key,title in [('manufacturer','Hersteller'),('product','Produkt'),('board','Board'),('cpu','Prozessor'),('arch','Architektur'),('os','System'),('kernel','Kernel')]:
                <div>
                  <dt>{{title}}</dt>
                  <dd>{{label(report[key])}}</dd>
                </div>
              % end
              <div>
                <dt>Arbeitsspeicher</dt>
                <dd>{{size(report['ram'])}}</dd>
              </div>
            </dl>
          </section>
          % if report['cards']:
            <h2>Speicherpools</h2>
            % include('pools.tpl', pools=report['cards'])
          % end
          % if report['volumes']:
            <h2>Logische Speicher &amp; Verbünde</h2>
          % end
          % for v in report['volumes']:
            <section>
              <div class="line">
                <strong>{{v['name']}} · {{v['kind']}}</strong>
                <b class="badge {{v['state']}}">{{v['state'].replace('_', ' ')}}</b>
              </div>
              <p>Mitglieder {{', '.join(v['members'])}}</p>
              % if v['size'] and v['used'] is not None:
                <progress aria-label="Verbundbelegung" max="{{v['size']}}" value="{{v['used']}}">
                </progress>
              % end
              {{size(v['size'])}} gesamt · {{size(v['used'])}} belegt · {{size(v['free'])}} frei
              <details>
                <summary>Technische Details</summary>
                <p>UUID · {{label(v['uuid'])}}</p>
                <p>Mountpoints · {{', '.join(v['mounts']) or 'nicht eingehängt'}}</p>
              </details>
            </section>
          % end

          <h2 id="disks">Physische Datenträger</h2>
          <!-- Each bar represents one filesystem, independent of partition size. -->
          <div class="legend" aria-label="Legende zur Speicherbelegung">
            <strong>Belegung</strong>
            <span><i class="used"></i>Belegt</span>
            <span><i class="free"></i>Frei</span>
            <span><i class="other"></i>Reserviert / sonstige</span>
            <span><i class="unmeasured"></i>Keine Einzelmessung</span>
          </div>
          % if report['hidden']:
            <!-- Keep recovery available even when every disk is hidden. -->
            <details class="excluded">
              <summary>Ausgeblendete Datenträger ({{len(report['hidden'])}})</summary>
              % for d in report['hidden']:
                <form method="post" action="/disks/visibility" class="line">
                  <input type="hidden" name="csrf" value="{{csrf}}">
                  <input type="hidden" name="disk" value="{{d['display_key']}}">
                  <strong>{{d['path']}} · {{disk_caption(d)}} · {{size(d['size'])}}</strong>
                  <button name="action" value="show">Einblenden</button>
                </form>
              % end
            </details>
          % end
          % for d in report['physical']:
            % h = d['health']
            % parts = [p for p in d.get('children',[]) if p['type']=='part']
            <section>
              <div class="line">
                <strong>{{d['path']}} · {{disk_caption(d)}}</strong>
                % if d['system']:
                  <b class="badge system">SYSTEM · geschützt</b>
                % end
                <b class="badge {{h['state']}}">{{h['state'].replace('_', ' ')}}</b>
                % if d['display_key']:
                  <form method="post" action="/disks/visibility">
                    <input type="hidden" name="csrf" value="{{csrf}}">
                    <input type="hidden" name="disk" value="{{d['display_key']}}">
                    <button class="hide-disk" name="action" value="hide" title="In beiden Webansichten ausblenden">Ausblenden</button>
                  </form>
                % end
              </div>
              <p>
                {{size(d['size'])}}
                % vendor = (d.get('vendor') or '').strip()
                % if vendor and vendor.upper() not in ('SCSI', 'ATA'):
                  · {{vendor}}
                % end
              </p>

              <!-- Equal widths keep even small boot partitions readable.
                   Only the shading is proportional to filesystem usage. -->
              % for part in parts or [d]:
                % usage = filesystem_usage(part)
                <div class="partition">
                  <div class="partition-label">
                    <strong>{{part['name']}} · {{size(part.get('size'))}}</strong>
                    <span>{{part.get('fstype') or 'ohne Typ'}} {{', '.join(mounts(part))}}</span>
                    % if usage:
                      <span class="usage">{{round(usage['widths']['used'])}} % belegt</span>
                    % end
                  </div>
                  % if usage:
                    <svg class="parts" role="img" aria-label="Belegung {{part['name']}}">
                      % offset = 0
                      % for kind,width in usage['widths'].items():
                        <rect class="{{kind}}" x="{{offset}}%" width="{{width}}%" height="100%"></rect>
                        % offset += width
                      % end
                    </svg>
                    <div class="partition-values">
                      {{size(usage['used'])}} belegt · {{size(usage['free'])}} frei
                      % if usage['other']:
                        · {{size(usage['other'])}} reserviert / sonstige
                      % end
                    </div>
                  % else:
                    <div class="parts unmeasured" role="img" aria-label="Keine Einzelmessung für {{part['name']}}"></div>
                  % end
                </div>
              % end
              <details>
                <summary>Gerät, Gesundheit und Dateisysteme</summary>
                % if not d['display_key']:
                  <p>Ohne eindeutige Geräte- oder Dateisystemkennung lässt sich dieses Laufwerk nicht dauerhaft ausblenden.</p>
                % end
                <dl>
                  <div>
                    <dt>Anzeigename</dt>
                    <dd>{{d['alias'] or 'Nicht vergeben'}}</dd>
                  </div>
                  <div>
                    <dt>Registrierung</dt>
                    <dd>{{d['registered'] or 'Nicht registriert'}}</dd>
                  </div>
                  <div>
                    <dt>Verbund</dt>
                    <dd>{{', '.join(d['pools']) or 'Keiner erkannt'}}</dd>
                  </div>
                  % for title,val in [('Gerätekennung',d['identity']),('Seriennummer',d.get('serial')),('Temperatur (°C)',h['temperature']),('Medienfehler',h['media_errors']),('Verschleiß (%)',h['wear']),('NVMe-Warnbits',h['critical_warning']),('eMMC-Lebensdauer',h['lifetime']),('eMMC Pre-EOL',h['pre_eol']),('SMART-Exitcode',h['smart_exit'])]:
                    <div>
                      <dt>{{title}}</dt>
                      <dd>{{label(val)}}</dd>
                    </div>
                  % end
                  % for key,val in h['sectors'].items():
                    <div>
                      <dt>{{key}}</dt>
                      <dd>{{label(val)}}</dd>
                    </div>
                  % end
                </dl>
                <div class="scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Gerät</th>
                        <th>Typ / Format</th>
                        <th>Größe</th>
                        <th>Mountpoint</th>
                        <th>Belegt</th>
                        <th>Verfügbar</th>
                      </tr>
                    </thead>
                    <tbody>

                      <!-- Show shared filesystem usage once in the volume section above. -->
                      % for n in walk(d):
                        % pooled = n.get('fstype') == 'btrfs' or n.get('type') not in ('disk','part')
                        <tr>
                          <td>{{n['name']}}</td>
                          <td>{{n['type']}} · {{n.get('fstype') or '—'}}</td>
                          <td>{{size(n['size'])}}</td>
                          <td>{{', '.join(mounts(n)) or '—'}}</td>
                          <td>{{'s. Verbund' if pooled else size(n.get('fsused'))}}</td>
                          <td>{{'s. Verbund' if pooled else size(n.get('fsavail'))}}</td>
                        </tr>
                        % if not pooled and n.get('fssize') and n.get('fsused') is not None:
                          <tr>
                            <td colspan="6">
                              <progress aria-label="Dateisystembelegung" max="{{n['fssize']}}" value="{{n['fsused']}}">
                              </progress>
                            </td>
                          </tr>
                        % end
                      % end
                    </tbody>
                  </table>
                </div>
              </details>
            </section>
          % end

        % end

        <!-- Incomplete observations are informational. Only actual health
             warnings belong above the overview cards. -->
        % if unknown or issues:
          <details class="measurements">
            <summary>Unvollständige Messwerte</summary>
            % if unknown:
              <p>Laufwerke mit unbekanntem Zustand: {{unknown}}</p>
            % end
            % if admin:
              % for issue in issues:
                <p>{{issue}}</p>
              % end
            % elif issues:
              <p>Einige Systemangaben fehlen.</p>
            % end
          </details>
        % end
      % end
    </main>
  </body>
</html>
