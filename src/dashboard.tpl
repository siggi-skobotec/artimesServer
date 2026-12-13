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
        % root = report['root']
        <div class="intro">
          <div>
            <small>SYSTEMÜBERSICHT · LESEZUGRIFF</small>
            <h1>{{report['host'] if admin else 'Mein Server'}}</h1>
            <p>Stand {{report['timestamp']}} · UTC</p>
          </div>
          <a href="/">Aktualisieren ↻</a>
        </div>
        % if urgent:
          <p role="alert">{{urgent}} Laufwerk(e) mit Warnung oder Fehler. Datensicherung und Zustand prüfen.</p>
        % end
        % if unknown or issues:
          <p class="notice">Unvollständige Messwerte · Gesundheitszustand unbekannt bei {{unknown}} Laufwerk(en).
            % if admin:
              {{' '.join(issues)}}
            % end
          </p>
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
            <h2>{{len(states)}} erkannt</h2>{{urgent}} Warnungen · {{unknown}} unbekannt</section>
        </div>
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
          <h2>Physische Datenträger</h2>
          % for d in report['disks']:
            % h = d['health']
            % parts = [p for p in d.get('children',[]) if p['type']=='part']
            <section>
              <div class="line">
                <strong>{{d['path']}} · {{label(d.get('model'))}}</strong>
                % if d['system']:
                  <b class="badge system">SYSTEM · geschützt</b>
                % end
                <b class="badge {{h['state']}}">{{h['state']}}</b>
              </div>
              <p>{{size(d['size'])}} · {{label(d.get('tran'))}} · {{label(d.get('vendor'))}}</p>
              % if parts and d['size']:
                % allocated = sum(p['size'] for p in parts)
                <svg class="parts" viewBox="0 0 1000 18" preserveAspectRatio="none" role="img" aria-label="Partitionen nach Größe">
                  <!-- Widths represent relative sizes in the chart, not physical offsets. -->
                  % offset = 0
                  % for part in parts:
                    % width = 1000*part['size']/d['size']
                    <rect x="{{offset}}" y="0" width="{{width}}" height="18">
                      <title>{{part['name']}} · {{size(part['size'])}}</title>
                    </rect>
                    % offset += width
                  % end
                </svg>
                <small>{{size(allocated)}} partitioniert · Anteile nach Größe</small>
                <div class="legend">
                  % for p in parts:
                    <span>{{p['name']}} · {{size(p['size'])}} · {{p.get('fstype') or 'ohne Typ'}}</span>
                  % end
                </div>
              % elif d.get('fssize') and d.get('fsused') is not None and d.get('fstype')!='btrfs':
                <progress aria-label="Belegung" max="{{d['fssize']}}" value="{{d['fsused']}}">
                </progress>
              % else:
                <p>{{d.get('fstype') or 'Keine Partitionen erkannt'}} · Rohkapazität {{size(d['size'])}}</p>
              % end
              <details>
                <summary>Gerät, Gesundheit und Dateisysteme</summary>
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

                      <!-- Show shared filesystem usage once in the volume section below. -->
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

          <h2>Logische Speicher &amp; Verbünde</h2>
          % if not report['volumes']:
            <p>Keine unterstützten Verbünde erkannt.</p>
          % end
          % for v in report['volumes']:
            <section>
              <div class="line">
                <strong>{{v['name']}} · {{v['kind']}}</strong>
                <b class="badge {{v['state']}}">{{v['state']}}</b>
              </div>
              <p>Mitglieder {{', '.join(v['members'])}} · {{', '.join(v['mounts']) or 'nicht eingehängt'}}</p>
              % if v['size'] and v['used'] is not None:
                <progress aria-label="Verbundbelegung" max="{{v['size']}}" value="{{v['used']}}">
                </progress>
              % end
              {{size(v['size'])}} gesamt · {{size(v['used'])}} belegt · {{size(v['free'])}} frei
              <details>
                <summary>Identität</summary>UUID {{label(v['uuid'])}}</details>
            </section>
          % end
        % end
      % end
    </main>
  </body>
</html>
