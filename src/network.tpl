<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
% if view=='details':
  % rebase('layout.tpl',title='Netzwerk & Erreichbarkeit',role='admin',active='/',script=None)
% end
% levels = dict(error='Fehler',fatal='Fatal',warning='Warnung',info='Info')
% def yes(value):
  % return 'Ja' if value else 'Nein' if value is False else 'Unbekannt'
% end
<section id="network-card" class="app-card">
  <div class="panel-head">
    <h2>Netzwerk &amp; Erreichbarkeit</h2>
    <b class="{{'HEALTHY' if net.get('ready') else 'WARNING'}}">{{'Betriebsbereit' if net.get('ready') else 'Unbekannt' if not net or net.get('stale') else 'Eingeschränkt'}}</b>
  </div>
  <p role="alert" hidden>Aktualisierung fehlgeschlagen. Angaben möglicherweise veraltet.</p>
  % if net.get('domain'):
    <strong>{{net['domain']}}</strong>
  % end
  % if net and not net.get('stale'):
    <dl>
      % for label,value,positive in [('Webserver',net.get('web'),'Betriebsbereit'),('Lokaler HTTPS-Zugriff',net['ready'],'Verfügbar'),('Lokale TLS-Zertifikate',net['tls'],'Gültig')]:
        <div><dt>{{label}}</dt><dd class="{{'HEALTHY' if value else 'UNKNOWN' if value is None else 'FAILED'}}">{{'✓ '+positive if value else '? Unbekannt' if value is None else '✕ Gestört'}}</dd></div>
      % end
      <div><dt>DynDNS</dt><dd>{{net['dns']}}</dd></div>
      <div><dt>Nextcloud über Domain · vom Server</dt><dd>{{net['public']}}</dd></div>
      <div><dt>Externe Erreichbarkeit</dt><dd>{{net['external']}}</dd></div>
    </dl>
    % for item in net['diagnostics'][:3 if view=='summary' else None]:
      <p class="diagnosis {{'FAILED' if item['severity'] in ('error','fatal') else 'WARNING' if item['severity']=='warning' else 'system'}}">{{levels[item['severity']]}} · {{item['message']}}</p>
    % end
    % if view=='summary' and len(net['diagnostics'])>3:
      <small>Weitere Meldungen in den Details</small>
    % end
  % else:
    <p>Keine aktuellen Prüfergebnisse verfügbar.</p>
  % end
  <div class="panel-head">
    <small>Letzte Prüfung · <time>{{net.get('checked_at','')}}</time></small>
    <div class="line"><a href="/network">{{'Details ›' if view=='summary' else 'Aktualisieren'}}</a><a href="/ddns">Konfiguration</a></div>
  </div>
</section>
% if view=='details' and net:
  <section>
    <h2>Netzwerk</h2>
    <dl>
      % for name,addresses in net.get('links',{}).items():
        <div><dt>{{name}}</dt><dd>{{', '.join(addresses)}}</dd></div>
      % end
      <div><dt>Letzte Adressänderung</dt><dd><time>{{net.get('address_change','')}}</time></dd></div>
    </dl>
    <h2>Caddy · {{net.get('version','')}}</h2>
    <dl>
      <div><dt>Dienst · Prozess</dt><dd>{{net.get('service','–')}} · {{yes(net.get('process'))}}</dd></div>
      <div><dt>Betriebszeit</dt><dd data-seconds>{{net.get('uptime')}}</dd></div>
      <div><dt>Admin-Socket</dt><dd>{{yes(net.get('admin'))}}</dd></div>
      <div><dt>Erwartete TCP-Ports</dt><dd>{{net.get('port','–')}}{{' · 443' if net.get('domain') else ''}}</dd></div>
      <div><dt>Bestätigte Management-Adressen</dt><dd>{{', '.join(net.get('active_names',[])) or '–'}}</dd></div>
      <div><dt>Nextcloud-Route vorbereitet</dt><dd>{{yes(net.get('published'))}}</dd></div>
      % cfg=net.get('configuration',{})
      <div><dt>Letzte Übernahme</dt><dd>{{cfg.get('message','–')}} · <time>{{cfg.get('at','')}}</time></dd></div>
      <div><dt>Wiederherstellungsversuche</dt><dd>{{net.get('attempts',0)}} · <time>{{net.get('recovery','')}}</time></dd></div>
    </dl>
  </section>
  <section>
    <h2>DynDNS · Joker.com</h2>
    <p>{{net.get('dns_domain') or 'Nicht konfiguriert'}} · <time>{{net.get('dns_checked','')}}</time></p>
    % for kind in ('A','AAAA'):
      % row=net.get('records',{}).get(kind,{})
      <h3>{{kind}} · {{row.get('message','Nicht konfiguriert')}}</h3>
      <dl>
        <div><dt>Zieladresse</dt><dd>{{row.get('ip') or '–'}}</dd></div>
        <div><dt>Öffentlich · Google DNS</dt><dd>{{', '.join(row.get('dns',[])) or '–'}}</dd></div>
        <div><dt>Lokale Auflösung</dt><dd>{{', '.join(net.get('answers',{}).get(kind,[])) or '–'}}</dd></div>
        <div><dt>TTL in Sekunden</dt><dd data-quantity>{{row.get('ttl') if row.get('ttl') is not None else '–'}}</dd></div>
        <div><dt>Provider-Antwort</dt><dd>{{row.get('provider') or '–'}}</dd></div>
        % for field,label in [('detected','IP ermittelt'),('attempt','Update versucht'),('confirmed','Update bestätigt'),('matched','DNS zuletzt korrekt')]:
          <div><dt>{{label}}</dt><dd><time data-epoch>{{row.get(field) or ''}}</time></dd></div>
        % end
      </dl>
    % end
  </section>
  <section>
    <h2>HTTPS und Nextcloud</h2>
    <p>Nextcloud intern · {{dict(ready='Erreichbar',not_ready='Gestört').get(net.get('internal'),'Unbekannt')}}</p>
    <p>Die Domainprüfung erfolgt vom Server aus. Split-DNS und NAT-Loopback können das Ergebnis beeinflussen. Ein externer Prüfstandort ist nicht eingerichtet.</p>
    % for name,row in net.get('paths',{}).items():
      <details>
        <summary>{{name}} · {{'Erreichbar' if row['ok'] else row['error']}} · <span data-quantity>{{row['latency_ms']}}</span> ms</summary>
        <p>{{row['host']}} · TCP {{row['port']}} · HTTP {{row.get('http','–')}} · <time>{{row['checked_at']}}</time></p>
        <p>TLS mit passendem Namen und gültiger Kette · {{yes(row['tls'])}} · {{row.get('issuer','–')}}</p>
        % if row['tls']:
          <p>Gültig von <time>{{row['valid_from']}}</time> bis <time>{{row['valid_until']}}</time> · noch <span data-seconds>{{row['remaining_seconds']}}</span></p>
        % end
        % if 'installed' in row:
          <p>Installiert · {{yes(row['installed'])}} · Wartung · {{yes(row['maintenance'])}} · Datenbankupgrade nötig · {{yes(row['needsDbUpgrade'])}}</p>
        % end
      </details>
    % end
  </section>
  <section><h2>Diagnosehistorie</h2>
    % for item in net['history']:
      <p><time>{{item['at']}}</time> · {{item['message']}}</p>
    % end
  </section>
% end
