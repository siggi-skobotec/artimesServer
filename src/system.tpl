<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
% rebase('layout.tpl', role='admin', active='/system', title='System', note='ADMIN · ARTIMESSERVER', script=None)
% if message:
  <p role="alert">{{message}}</p>
  <a href="/system">Zurück zum System</a>
% elif data:
  % leds = data['leds']
  % labels = dict(sata1='SATA 1', sata2='SATA 2', m2_1='M.2 1', m2_2='M.2 2', m2_3='M.2 3', m2_4='M.2 4')
  % modes = dict(disabled='Nicht eingerichtet', auto='Automatisch', off='Aus')
  % if accepted in ('leds','update','reboot'):
    <p role="status">{{dict(leds='LED-Einstellungen gespeichert.',update='Update angefordert. Status nach der Installation aktualisieren.',reboot='Neustart angefordert. Nach dem Hochfahren erneut anmelden.')[accepted]}}</p>
  % end
  % if leds['supported'] or leds['error']:
    <section>
      <div class="panel-head"><h2>LincStation N1 · Laufwerksanzeigen</h2><strong>{{modes[leds['mode']]}}</strong></div>
      % if leds['error']:
        <p role="alert">{{leds['error']}}</p>
      % end
      % if leds['supported']:
        <p>Belegte Plätze leuchten weiß. Bei einer Warnung oder einem Ausfall blinkt die betroffene LED zweimal pro Sekunde. Leere Plätze bleiben dunkel.</p>
        <form method="post" action="/system">
          <input type="hidden" name="csrf" value="{{csrf}}">
          <input type="hidden" name="action" value="leds">
          <label>Anzeige
            <select name="mode">
              <option value="auto" {{'selected' if leds['mode']=='auto' else ''}}>Automatisch nach Laufwerkszustand</option>
              <option value="off" {{'selected' if leds['mode']=='off' else ''}}>Alle gesteuerten Laufwerks-LEDs ausschalten</option>
            </select>
          </label>
          % usb = leds.get('usb', 'backup')
          % choices = leds.get('choices', {})
          <label>Front-LED &lt;..&gt; · USB-Laufwerk
            <select name="usb">
              <option value="backup" {{'selected' if usb=='backup' else ''}}>Automatisch · USB-Laufwerk im BACKUP-Pool</option>
              % if usb not in ('backup', 'off') and usb not in choices:
                <option value="{{usb}}" selected>Zugeordnetes USB-Laufwerk fehlt</option>
              % end
              <option value="off" {{'selected' if usb=='off' else ''}}>Ausschalten</option>
              % for key,disk in choices.items():
                <option value="{{key}}" {{'selected' if key==usb else ''}}>{{disk['caption']}} · {{size(disk['size'])}} · /dev/{{disk['name']}}</option>
              % end
            </select>
          </label>
          <small>Bei mehreren USB-Backup-Laufwerken bitte eines auswählen. Fehlt das zugeordnete Laufwerk, blinkt die LED zweimal pro Sekunde.</small>
          <details>
            <summary>Steckplätze zuordnen</summary>
            <div class="grid">
              % for index, name in enumerate(labels):
                <label>LED {{labels[name]}}
                  <select name="slot{{index}}">
                    % for port in list(labels)[:2] if index < 2 else list(labels)[2:]:
                      <option value="{{port}}" {{'selected' if leds['order'][index]==port else ''}}>{{labels[port]}}</option>
                    % end
                  </select>
                </label>
              % end
            </div>
          </details>
          <small>Experimentelle SMBus-Steuerung. Bei abweichender Hardware sind Schäden möglich. Betriebsanzeige und Lichtleiste bleiben unverändert.</small>
          <label><input type="checkbox" name="confirm" value="yes" required>Controller und Steckplatzzuordnung geprüft</label>
          <label>ArtimesServer-Adminpasswort<input type="password" name="password" autocomplete="current-password" maxlength="256" required></label>
          <button>LED-Einstellungen übernehmen</button>
        </form>
      % end
    </section>
  % end
  % if data['job']:
    <section><h2>Letzter Systemauftrag</h2><p>{{data['job']['stage']}}</p><small>{{data['job']['time']}}</small></section>
  % end
  <div class="grid system-actions">
    % for action,title,description,button in [('update','ArtimesServer aktualisieren','Aktuellen Stand von GitHub (main) abrufen und mit install.sh --update installieren. Die Verwaltung kann kurz ausfallen.','Update starten'),('reboot','Server neu starten','Alle Verbindungen werden getrennt. Speichern Sie offene Dokumente vor dem Neustart.','Server neu starten')]:
      <section class="surface">
        <h2>{{title}}</h2>
        % if action == 'update':
          % check = data.get('check')
          % if check:
            % if not check['remote']:
              <strong class="WARNING">GitHub-Prüfung fehlgeschlagen</strong>
            % elif data['revision'] == 'lokal':
              <strong>Lokale Version ohne Git-Kennung</strong>
            % elif check['remote'] == data['revision']:
              <strong class="HEALTHY">ArtimesServer ist aktuell</strong>
            % else:
              <strong class="WARNING">Andere Version auf GitHub verfügbar</strong>
            % end
          % end
          <dl>
            <div><dt>Installiert</dt><dd>{{data['revision'][:12]}}</dd></div>
            % if check:
              <div><dt>GitHub · main</dt><dd>{{(check['remote'] or '–')[:12]}}</dd></div>
              <div><dt>Zuletzt geprüft</dt><dd><time>{{check['checked']}}</time></dd></div>
            % end
          </dl>
          % if check:
            <small>Beim Öffnen und Aktualisieren dieser Seite wird GitHub höchstens alle zwei Minuten abgefragt.</small>
          % end
        % end
        <p>{{description}}</p>
        % if data['busy']:
          <p role="status">Systemauftrag läuft.</p>
        % else:
          <details>
            <summary>{{button}}</summary>
            <form method="post" action="/system">
              <input type="hidden" name="csrf" value="{{csrf}}">
              <input type="hidden" name="action" value="{{action}}">
              <label>ArtimesServer-Adminpasswort<input type="password" name="password" autocomplete="current-password" maxlength="256" required></label>
              <label><input type="checkbox" name="confirm" value="yes" required>{{button}} bestätigen</label>
              <button class="{{'danger' if action=='reboot' else ''}}">{{button}}</button>
            </form>
          </details>
        % end
      </section>
    % end
  </div>
% end
