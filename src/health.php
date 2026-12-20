<?php
// SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
// SPDX-License-Identifier: GPL-3.0-or-later
// See NOTICE for attribution and LICENSE for the license terms.
// Sent over stdin to the owned cloud container as www-data. No web route,
// bootstrap, shell interpolation or credentials in command arguments.
ini_set('display_errors', '0');
ini_set('log_errors', '0');
error_reporting(0);

function probe() {
    $mode = getenv('ARTIMES_PROBE');
    $url = getenv('ARTIMES_URL');
    if ($url) {
        // URLs come exclusively from the daemon. Do not follow redirects or
        // disable CA/host verification even for a provisional certificate.
        $curl = curl_init($url);
        $body = '';
        curl_setopt_array($curl, [
            CURLOPT_TIMEOUT => 6, CURLOPT_CONNECTTIMEOUT => 3,
            CURLOPT_FOLLOWLOCATION => false, CURLOPT_MAXFILESIZE => 1048576,
            CURLOPT_WRITEFUNCTION => function ($handle, $part) use (&$body) {
                if (strlen($body) + strlen($part) > 1048576) return 0;
                $body .= $part;
                return strlen($part);
            }
        ]);
        $ok = curl_exec($curl);
        return ['code'=>curl_getinfo($curl, CURLINFO_RESPONSE_CODE),
                'tls'=>curl_errno($curl) === 60, 'body'=>$ok ? $body : ''];
    }

    $CONFIG = [];
    require 'config/config.php';
    $cfg = $CONFIG;
    if ($mode === 'data') {
        $path = $cfg['datadirectory'];
        return ['writable'=>is_dir($path) && is_readable($path) && is_writable($path)
                            && is_file($path.'/.ncdata')];
    }
    if ($mode === 'size') {
        // Only a physical fallback. Run du with an argument vector and
        // without crossing mount boundaries or following symbolic links.
        $p = proc_open(['timeout','180','du','-sx','-B1','--',$cfg['datadirectory']],
                       [1=>['pipe','w'],2=>['file','/dev/null','w']], $pipes);
        $line = fgets($pipes[1]);
        fclose($pipes[1]);
        if (proc_close($p) || !preg_match('/^(\d+)\s/', $line, $match)) throw new Exception();
        return ['physical_bytes'=>(int)$match[1]];
    }
    if ($mode === 'logs') {
        // Stream only timestamps of relevant events. Resume by inode/offset,
        // starting near the end of large logs. Never export messages or paths.
        if (($cfg['log_type'] ?? 'file') !== 'file') throw new Exception();
        $f = fopen($cfg['logfile'] ?? $cfg['datadirectory'].'/nextcloud.log','rb');
        $st = fstat($f);
        $offset = (int)getenv('ARTIMES_OFFSET');
        $same = $st['ino'] === (int)getenv('ARTIMES_INODE') && $offset <= $st['size'];
        $start = $same ? $offset : max(0, $st['size']-4194304);
        fseek($f, $start);
        $events = [];
        while (ftell($f) < $start + 4194304 && ($line = fgets($f, 131072)) !== false) {
            $entry = json_decode($line, true);
            if (($entry['level'] ?? 0) >= 3 && isset($entry['time'])) {
                $t = is_numeric($entry['time']) ? (int)$entry['time'] : strtotime($entry['time']);
                if ($t && $t >= time()-86400) $events[] = $t;
            }
        }
        return ['inode'=>$st['ino'], 'offset'=>ftell($f), 'events'=>$events,
                'partial'=>!$same && $start > 0 || ftell($f) < $st['size']];
    }
    if (str_starts_with($mode, 'redis')) {
        // Read the same credentials and host used by the managed image.
        $redis = new Redis();
        $settings = $cfg['redis'] ?? [];
        $host = $settings['host'] ?? getenv('REDIS_HOST');
        // The image can persist the TCP transport in its host field.
        // Accept only the two spellings of our Compose service. Never
        // send the managed password to an arbitrary host or URL.
        if (!in_array($host, ['redis', 'tcp://redis'], true)) {
            return ['configuration_error' => true];
        }
        $redis->connect('redis', $settings['port'] ?? 6379, 3);
        $redis->setOption(Redis::OPT_READ_TIMEOUT, 3);
        if (!$redis->auth($settings['password'] ?? trim(file_get_contents('/run/secrets/redis')))) throw new Exception();
        if (isset($settings['dbindex'])) $redis->select($settings['dbindex']);
        if ($mode === 'redis') return ['pong'=>in_array($redis->ping(), [true,'PONG','+PONG'], true)];
        if ($mode === 'redis_stats') {
            $keys = ['redis_version','uptime_in_seconds','used_memory','used_memory_peak','maxmemory',
                     'connected_clients','rejected_connections','keyspace_hits','keyspace_misses',
                     'evicted_keys','mem_fragmentation_ratio','aof_enabled','rdb_last_bgsave_status','maxmemory_policy'];
            return array_intersect_key($redis->info(),array_flip($keys)) + array_fill_keys($keys,null);
        }
        if ($mode !== 'redis_write') throw new Exception();
        for ($i=0; $i<3; $i++) {
            $key = 'artimes:healthcheck:'.bin2hex(random_bytes(16));
            $value = bin2hex(random_bytes(16));
            if (!$redis->set($key,$value,['nx','ex'=>30])) continue;
            // Atomic compare-and-delete also protects against expiry followed
            // by another writer reusing the key. TTL covers interrupted tests.
            $same = $redis->get($key) === $value;
            $removed = $redis->eval('if redis.call("get",KEYS[1]) == ARGV[1] then return redis.call("del",KEYS[1]) else return 0 end',[$key,$value],1);
            return ['verified'=>$same && $removed === 1];
        }
        throw new Exception();
    }

    // Use the application account, never the MariaDB root credential. Only
    // fixed SELECT/SHOW statements and strictly validated identifiers.
    $name = $cfg['dbname'];
    $prefix = $cfg['dbtableprefix'] ?? 'oc_';
    if (!preg_match('/^[a-zA-Z0-9_]+$/D',$name) || !preg_match('/^[a-zA-Z0-9_]*$/D',$prefix)) throw new Exception();
    if (!in_array($cfg['dbhost'],['db','db:3306'],true)) throw new Exception();
    $db = new PDO("mysql:host=db;dbname=$name",$cfg['dbuser'],$cfg['dbpassword'],
                  [PDO::ATTR_TIMEOUT=>3,PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION]);
    $table = $prefix.'appconfig';
    if ($mode === 'db') {
        $ok = (int)$db->query('SELECT 1')->fetchColumn() === 1;
        $db->query("SELECT 1 FROM ".$table." LIMIT 1")->closeCursor();
        return ['sql'=>$ok];
    }
    if ($mode === 'cron') {
        $last = $db->query("SELECT configvalue FROM ".$table." WHERE appid='core' AND configkey='lastcron' LIMIT 1")->fetchColumn();
        return ['lastcron'=>$last ? (int)$last : null];
    }
    if ($mode === 'integration') {
        // Verify both directions without requesting a document or creating
        // a WOPI token. Only booleans leave the Nextcloud container.
        $app = $db->query("SELECT configkey,configvalue FROM ".$table.
            " WHERE appid='richdocuments' AND configkey IN ".
            "('enabled','wopi_url','public_wopi_url','wopi_callback_url','wopi_allowlist')"
        )->fetchAll(PDO::FETCH_KEY_PAIR);
        $ranges = array_map('trim', explode(',', $app['wopi_allowlist'] ?? ''));
        $office = getenv('ARTIMES_OFFICE_IP');
        // Mirror the managed image's reverse-proxy settings. An empty
        // condition applies HTTPS to every peer, including internal Office.
        $protocol = getenv('OVERWRITEPROTOCOL') ?: ($cfg['overwriteprotocol'] ?? '');
        $condition = getenv('OVERWRITECONDADDR') ?: ($cfg['overwritecondaddr'] ?? '');
        $internalHttp = strtolower($protocol) !== 'https' || preg_match('/'.$condition.'/', $office) === 0;
        return ['internal_http'=>$internalHttp, 'enabled'=>($app['enabled'] ?? '')==='yes',
                'internal'=>rtrim($app['wopi_url'] ?? '', '/')===getenv('ARTIMES_OFFICE'),
                'callback'=>rtrim($app['wopi_callback_url'] ?? '', '/')===getenv('ARTIMES_CALLBACK'),
                'allowlist'=>in_array($office, $ranges, true) || in_array($office.'/32', $ranges, true),
                'public'=>rtrim($app['public_wopi_url'] ?? '', '/')===getenv('ARTIMES_PUBLIC')];
    }
    if ($mode === 'db_stats') {
        $keys = ['Uptime','Threads_connected','Threads_running','Max_used_connections','Connections','Aborted_connects','Aborted_clients',
                 'Questions','Slow_queries','Innodb_deadlocks','Innodb_buffer_pool_reads',
                 'Innodb_buffer_pool_read_requests','Innodb_row_lock_waits','Innodb_row_lock_time','Bytes_received','Bytes_sent'];
        $status = $db->query('SHOW GLOBAL STATUS')->fetchAll(PDO::FETCH_KEY_PAIR);
        $out = array_intersect_key($status,array_flip($keys)) + array_fill_keys($keys,null);
        $out['log_file'] = (bool)$db->query('SELECT @@global.log_error')->fetchColumn();
        $out['max_connections'] = $db->query('SELECT @@global.max_connections')->fetchColumn();
        return $out;
    }
    if ($mode === 'db_size') {
        $sql = ' FROM information_schema.tables WHERE TABLE_SCHEMA=DATABASE()';
        $bytes = 'COALESCE(DATA_LENGTH,0)+COALESCE(INDEX_LENGTH,0)';
        $sizes = $db->query("SELECT COUNT(*),SUM($bytes)".$sql)->fetch(PDO::FETCH_NUM);
        $top = $db->query("SELECT TABLE_NAME,$bytes".$sql." ORDER BY 2 DESC LIMIT 5")->fetchAll(PDO::FETCH_KEY_PAIR);
        return ['schema'=>$name,'tables'=>(int)$sizes[0],'estimated_bytes'=>(int)$sizes[1],'largest'=>$top];
    }
    throw new Exception();
}

try {
    echo json_encode(probe(), JSON_THROW_ON_ERROR);
} catch (Throwable $e) {
    // Exception strings can include connection strings and SQL text.
    exit(1);
}
