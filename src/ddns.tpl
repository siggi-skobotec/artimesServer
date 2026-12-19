<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
% rebase('layout.tpl', role='admin', active='/ddns', title='DDNS & HTTPS', note='ADMIN · NEXTCLOUD', script='/ddns.js')
  % if message:
    <p role="alert">{{message}}</p>
    <a href="/ddns">Zurück zu DDNS</a>
  % elif data:
    % result = data['result']
    % tls = result.get('certificate', {})
    % if not data['domain']:
      <p>Richten Sie zuerst unter Anwendungen eine Nextcloud mit öffentlichem Domainnamen ein.</p>
    % else:
      <section id="domain-test" data-follow="{{'yes' if data.get('following') else 'no'}}">
        <div class="line">
          <strong>{{data['domain']}}</strong>
          % if data['active']:
            <form method="post" action="/ddns" id="recheck">
              <input type="hidden" name="csrf" value="{{csrf}}">
              <input type="hidden" name="action" value="recheck">
              <button type="submit">Erneut prüfen</button>
            </form>
          % end
          % if not data['bound']:
            <b class="badge">DDNS aus</b>
          % elif not data['active']:
            <b class="badge">DDNS pausiert · Nextcloud deaktiviert</b>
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
        % if data['active'] and not data.get('published',True):
          <p class="WARNING">Nextcloud-Route inaktiv. DynDNS läuft weiter. <a href="/network">Netzwerkdetails öffnen</a></p>
        % end
        <small role="status">{{'Manuell geprüft · keine DNS-Einträge geändert.' if data.get('preview') else ''}}</small>
        % if result:
          % if result.get("dns_checked"):
            <p>Öffentliches DNS abgefragt · <time>{{result['dns_checked']}}</time></p>
          % end
          % if result.get("checked"):
            <p>{{'Letzter gespeicherter Stand' if data['overdue'] or not data['active'] else 'Zieladresse und Zertifikat geprüft'}} · <time>{{result['checked']}}</time></p>
          % end
          % for kind,row in result['records'].items():
            <h2>{{'IPv4 · A' if kind == 'A' else 'IPv6 · AAAA'}}</h2>
            <dl>
              <div><dt>Öffentliche Zieladresse</dt><dd>{{row['ip'] or '–'}}</dd></div>
              <div><dt>Öffentliches DNS</dt><dd>{{', '.join(row['dns']) or '–'}}</dd></div>
              <div><dt>Abgleich</dt><dd>{{row['message']}}</dd></div>
            </dl>
            % if row['updated'] or row['changed']:
              <p>IP-Wechsel erkannt · <time>{{row['changed'] or '–'}}</time> · Joker-Bestätigung · <time>{{row['updated'] or '–'}}</time></p>
            % end
          % end
        % end
        <h2>HTTPS · Caddy</h2>
        % if data['overdue'] or not data['active']:
          <p>Kein aktueller Zertifikatsstatus.</p>
        % elif tls.get('trusted'):
          <p>{{tls['issuer']}} · Gültig bis <time>{{tls['expiry']}}</time> · Automatische Erneuerung durch Caddy</p>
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
              <label>DynDNS-Benutzername<input name="login" autocomplete="off" maxlength="256" placeholder="{{'Leer lassen zum Beibehalten' if data['bound'] else ''}}" {{'' if data['bound'] else 'required'}}></label>
              <label>DynDNS-Passwort<input type="password" name="token" autocomplete="new-password" maxlength="256" placeholder="{{'Leer lassen zum Beibehalten' if data['bound'] else ''}}" {{'' if data['bound'] else 'required'}}></label>
              <label>Wiederholung bei Abweichung<select name="interval">
                % for minutes in data['intervals']:
                  <option value="{{minutes}}" {{'selected' if minutes == data['interval'] else ''}}>Nach {{minutes}} min</option>
                % end
              </select></label>
            </div>
            <p>DNS-Abfrage bei jedem Seitenaufruf. Nach einer Joker-Bestätigung prüft der Server bis zu fünf Minuten lang alle 15 Sekunden nach. Die Zieladresse wird alle fünf Minuten geprüft. ArtimesServer ermittelt die Adresse bei Joker und prüft den öffentlichen DNS-Stand über Google Public DNS. Bei Abweichungen aktualisiert er die ausgewählten Einträge.</p>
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
