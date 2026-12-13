<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
<!-- Both admin pages use this fragment. Member observations are supplied
     by the read-only inventory and never modify a confirmed storage plan. -->
% states = {'READY': ('HEALTHY', 'Bereit'), 'DEGRADED': ('WARNING', 'Eingeschränkt'), 'MISSING': ('FAILED', 'Fehlt')}
% for pool in pools:
  % color, status = states.get(pool['state'], ('WARNING', 'Unbekannt'))
  % usage = filesystem_usage(pool.get('usage', {}))
  <section class="pool">
    <div class="line pool-title">
      <h2>{{pool['name']}}</h2>
      <span class="badge">{{pool['mode']}}</span>
      <span class="pool-count">{{len(pool['members'])}} {{'Laufwerk' if len(pool['members']) == 1 else 'Laufwerke'}}</span>
      <b class="badge {{color}}">{{status}}</b>
    </div>

    <!-- A pool owns one capacity bar, even when DATA and DOCKER
         both expose the same bytes via separate mountpoints. -->
    % if usage:
      <div class="line pool-values">
        <strong>{{size(pool['usage']['fssize'])}} Gesamtkapazität</strong>
        <span>{{round(usage['widths']['used'])}} % belegt</span>
      </div>
      <svg class="parts" role="img" aria-label="Speicherbelegung {{pool['name']}}">
        % offset = 0
        % for kind,width in usage['widths'].items():
          <rect class="{{kind}}" x="{{offset}}%" width="{{width}}%" height="100%"></rect>
          % offset += width
        % end
      </svg>
      <div class="legend">
        <span><i class="used"></i>{{size(usage['used'])}} belegt</span>
        <span><i class="free"></i>{{size(usage['free'])}} frei</span>
        % if usage['other']:
          <span><i class="other"></i>{{size(usage['other'])}} reserviert / sonstige</span>
        % end
      </div>
    % else:
      <div class="parts unmeasured" role="img" aria-label="Keine Belegungsdaten"></div>
      <p>Ca. {{size(pool['net'])}} nutzbar · Belegung nicht verfügbar</p>
    % end

    <!-- These indicators are read-only and never enter a submitted form. -->
    <div class="line purposes" role="group" aria-label="Verwendungszwecke">
      % for flag in flags:
        <label><input type="checkbox" disabled {{'checked' if flag in pool['flags'] else ''}}> {{flag}}</label>
      % end
    </div>
    <!-- Keep a textual state alongside the color. A missing sensor
         is distinct from a measured temperature of zero degrees. -->
    <div class="pool-members">
      % for member in pool['members']:
        % health = member['health']
        <div class="member {{health['state']}}">
          <div class="line">
            <strong>{{member['name']}}</strong>
            % if health.get('temperature') is not None:
              <b>{{health['temperature']}} °C</b>
            % end
          </div>
          <span>{{health['state'].replace('_', ' ')}}</span>
        </div>
      % end
    </div>
    <details>
      <summary>Technische Details</summary>
      <dl>
        <div><dt>Dateisystem</dt><dd>{{pool['filesystem']}}</dd></div>
        <div><dt>UUID</dt><dd>{{pool['uuid']}}</dd></div>
        <div><dt>Bruttokapazität</dt><dd>{{size(pool['gross'])}}</dd></div>
      </dl>
      <h3>Laufwerke</h3>
      % for member in pool['members']:
        <p><b>{{member['name']}} · {{disk_caption(member)}}</b> · {{size(member['size'])}}<br>
          Seriennummer · {{member.get('serial') or 'Unbekannt'}}
          % if member['identity'] != member.get('serial'):
            <br>Kennung · {{member['identity']}}
          % end
        </p>
        % h = member['health']
        % for title,key in [('Medienfehler', 'media_errors'), ('Verschleiß (%)', 'wear'), ('NVMe-Warnbits', 'critical_warning'), ('SMART-Exitcode', 'smart_exit')]:
          % if h.get(key) is not None:
            <div>{{title}} · {{h[key]}}</div>
          % end
        % end
        % for key,value in h.get('sectors', {}).items():
          <div>{{key}} · {{value}}</div>
        % end
      % end
      <h3>Mountpoints</h3>
      % for flag,path in pool['mounts'].items():
        <p>{{flag}} · <code>{{path}}</code></p>
      % end
    </details>
  </section>
% end
