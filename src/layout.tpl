<!-- SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG) -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- See NOTICE for attribution and LICENSE for the license terms. -->
<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ArtimesServer · {{title}}</title>
  <link rel="stylesheet" href="{{assets}}/style.css">
  <script defer src="{{assets}}/layout.js"></script>
  % if script:
    <script defer src="{{assets}}{{script}}"></script>
  % end
</head>
<body>
  <div class="library" aria-hidden="true"></div>
  % if role:
    <nav class="navigation surface" aria-label="Hauptmenü">
      % links = [('/', 'home', 'Übersicht')]
      % if role == 'admin':
        % links.extend([('/storage', 'disk', 'Speicher verwalten'), ('/docker', 'cube', 'Docker'), ('/ddns', 'sys', 'DDNS & HTTPS')])
      % end
      % for url,icon,label_text in links:
        <a class="nav-link" title="{{label_text}}" href="{{url}}" {{!'aria-current="page"' if url == active else ''}}>
          <svg class="ico" aria-hidden="true" focusable="false"><use href="{{assets}}/artimes-icons.svg#{{icon}}"></use></svg>
          <span>{{label_text}}</span>
        </a>
      % end
      <form action="/logout" method="post">
        <input type="hidden" name="csrf" value="{{csrf}}">
        <small>{{role.upper()}}</small>
        <button title="Abmelden">
          <svg class="ico" aria-hidden="true"><use href="{{assets}}/artimes-icons.svg#logout"></use></svg>
          <span>Abmelden</span>
        </button>
      </form>
    </nav>
  % end
  <main id="scroll" tabindex="0" aria-label="{{title}}">
    <div class="stack">
      % if role and active != '/':
        <section>
          <div class="panel-head">
            <div>
              % if get('note'):
                <small>{{note}}</small>
              % end
              <h1>{{title}}</h1>
            </div>
            <a class="refresh" href="{{active}}">Status aktualisieren</a>
          </div>
        </section>
      % end
      {{!base}}
    </div>
  </main>
</body>
</html>
