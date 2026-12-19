<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
% rebase('layout.tpl', title=problem[1] if problem else ('Übersicht' if role else 'Anmeldung'), active='/', script='/usage.js' if role and report and not problem else None)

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
          <small>SERVERVERWALTUNG</small>
          <h1>Anmelden</h1>
          <p>Öffnen Sie die Systemübersicht mit Ihrem lokalen Konto.</p>
          <form action="/login" method="post">
            <input type="hidden" name="csrf" value="{{csrf}}">
            <label>Benutzername<input name="name" autocomplete="username" required autofocus maxlength="32">
            </label>
            <label>Passwort<input type="password" name="password" autocomplete="current-password" maxlength="256" required>
            </label>
            <button>Zur Übersicht</button>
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
        <section>
          <div class="panel-head">
            <div>
              <h1>{{report['host'] if admin else 'Mein Server'}}</h1>
              <p class="title-note">Systemübersicht · Lesezugriff · <svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#clock"></use></svg>Stand <time>{{report['timestamp']}}</time></p>
            </div>
            <a class="refresh" href="/">Aktualisieren</a>
          </div>
        % if urgent:
          <p role="alert">{{urgent}} {{'Laufwerk' if urgent == 1 else 'Laufwerke'}} mit Warnung oder Fehler. Datensicherung und Zustand prüfen.</p>
        % end
        % if report['hidden_alarms']:
          <p role="alert">Warnung bei ausgeblendeten Laufwerken ({{report['hidden_alarms']}}). Bitte in der Admin-Ansicht prüfen.</p>
        % end

        <!-- Common overview for both roles. Missing values remain distinct from zero. -->
        <div class="metrics">
          <section>
            <small>VERWALTUNG</small>
            <h2 class="HEALTHY"><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#check"></use></svg>Erreichbar</h2>Version {{report['version']}} · {{report['revision'][:12]}}</section>
          <section>
            <small>SYSTEMDATEISYSTEM</small>
            <h2><span data-quantity>{{size(root['free'])}}</span> frei</h2>
            <progress aria-label="Systembelegung" max="{{root['size'] or 1}}" value="{{root['used']}}">
            </progress>
            <span data-quantity>{{size(root['used'])}}</span> belegt von <span data-quantity>{{size(root['size'])}}</span></section>
          <section>
            <small>LAUFWERKE</small>
            <h2>{{len(states)}} sichtbar</h2>
            {{urgent}} {{'Warnung' if urgent == 1 else 'Warnungen'}}
            % if unavailable:
              · {{unavailable}} ohne SMART
            % end
          </section>
        </div>
        </section>
        % if admin:
          % include('network.tpl', net=report.get('network',{}),view='summary')
        % end
        <!-- Both roles share the same history without application identifiers. -->
        <section class="line compact range-picker">
          <h2>Systemauslastung</h2>
          <div class="line">
            <button type="button" data-range="60m" aria-pressed="true">60 Minuten</button>
            <button type="button" data-range="24h" aria-pressed="false">24 Stunden</button>
          </div>
        </section>
        <section class="grid usage" aria-label="Live-Auslastung">
          % for key,title in [('cpu','CPU-Auslastung'),('ram','RAM-Auslastung')]:
            <section id="usage-{{key}}">
              <div class="line">
                <h2>{{title}}</h2>
                <strong>–</strong>
              </div>
              <div class="usage-detail">Messung startet …</div>
              <svg class="range" viewBox="0 0 100 8" preserveAspectRatio="none" aria-label="Minimum, Median und Maximum der letzten 15 Sekunden"></svg>
              <svg class="history" viewBox="0 0 288 100" preserveAspectRatio="none" aria-label="Auslastung im Zeitverlauf"></svg>
              <div class="line usage-axis"><span>Vor 60 min</span><span>0–100 %</span><span>Jetzt</span></div>
            </section>
          % end
        </section>
        <noscript>Für die Live-Auslastung bitte JavaScript aktivieren.</noscript>
        % if admin:

          <!-- Only the administrator receives the full inventory tree. -->
          <section>
            <h2>Hardware &amp; Betriebssystem</h2>
            <div class="grid hardware">
              % for group in [[('manufacturer','Hersteller'),('product','Produkt'),('board','Mainboard'),('cpu','Prozessor')], [('arch','Architektur'),('ram','Arbeitsspeicher'),('os','Betriebssystem'),('kernel','Kernel')]]:
                <dl>
                  % for key,title in group:
                    <div>
                      <dt>{{title}}</dt>
                      % if key == 'ram':
                        <dd data-quantity>{{size(report[key])}}</dd>
                      % else:
                        <dd>{{label(report[key])}}</dd>
                      % end
                    </div>
                  % end
                </dl>
              % end
            </div>
          </section>
          % if report['cards']:
            <section><h2>Speicherpools</h2>
            % include('pools.tpl', pools=report['cards'])
            </section>
          % end
          % if report['volumes']:
            <section><h2>Logische Speicher &amp; Verbünde</h2>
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
              <span data-quantity>{{size(v['size'])}}</span> gesamt · <span data-quantity>{{size(v['used'])}}</span> belegt · <span data-quantity>{{size(v['free'])}}</span> frei
              <details>
                <summary>Technische Details</summary>
                <p>UUID · {{label(v['uuid'])}}</p>
                <p>Mountpoints · {{', '.join(v['mounts']) or 'nicht eingehängt'}}</p>
              </details>
            </section>
          % end

          % if report['volumes']:
            </section>
          % end
          <section id="disks">
          <h2>Physische Datenträger</h2>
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
                  <strong>{{d['path']}} · {{disk_caption(d)}} · <span data-quantity>{{size(d['size'])}}</span></strong>
                  <button name="action" value="show">Einblenden</button>
                </form>
              % end
            </details>
          % end
          </section>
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
                <span data-quantity>{{size(d['size'])}}</span>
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
                    <strong>{{part['name']}} · <span data-quantity>{{size(part.get('size'))}}</span></strong>
                    <span>{{part.get('fstype') or 'ohne Typ'}} {{', '.join(mounts(part))}}</span>
                    % if usage:
                      <span class="usage"><span data-quantity>{{round(usage['widths']['used'])}} % belegt</span></span>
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
                      <span data-quantity>{{size(usage['used'])}}</span> belegt · <span data-quantity>{{size(usage['free'])}}</span> frei
                      % if usage['other']:
                        · <span data-quantity>{{size(usage['other'])}}</span> reserviert / sonstige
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
                      <dd {{'data-quantity' if isinstance(val, (int, float)) else ''}}>{{label(val)}}</dd>
                    </div>
                  % end
                  % for key,val in h['sectors'].items():
                    <div>
                      <dt>{{key}}</dt>
                      <dd {{'data-quantity' if isinstance(val, (int, float)) else ''}}>{{label(val)}}</dd>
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
                          <td><span data-quantity>{{size(n['size'])}}</span></td>
                          <td>{{', '.join(mounts(n)) or '—'}}</td>
                          <td><span data-quantity>{{'s. Verbund' if pooled else size(n.get('fsused'))}}</span></td>
                          <td><span data-quantity>{{'s. Verbund' if pooled else size(n.get('fsavail'))}}</span></td>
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
            <summary><svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#info"></use></svg>Unvollständige Messwerte</summary>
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
