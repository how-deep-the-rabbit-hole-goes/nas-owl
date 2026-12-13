<?php
// nas_owl/web/settings.php - speichert die Einstellungen der NAS-App (Intervall, SMART-Abstand, mDNS).
// init.sh verlinkt die Datei nur nach /var/www/apps/nas_owl: Dorthin laesst der WD-Webserver (nasAdmin)
// nur Browser durch, die im Dashboard angemeldet sind. Die PHP-Anmeldepruefung von OS5 prueft nichts
// (login_check() gibt immer 1 zurueck), deshalb verweigert sich die Datei unter jedem anderen Pfad.
// Hier wird nur geprueft; speichern und anwenden macht collect.sh --settings (prueft die Werte noch einmal).
// SPDX-License-Identifier: MIT

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

function antwort($code, $daten)
{
    http_response_code($code);
    echo json_encode($daten);
    exit;
}

$uri = isset($_SERVER['REQUEST_URI']) ? $_SERVER['REQUEST_URI'] : '';
if (strpos($uri, '/apps/nas_owl/') !== 0) {
    antwort(403, array('error' => 'only below /apps/nas_owl/'));
}
if (!isset($_SERVER['REQUEST_METHOD']) || $_SERVER['REQUEST_METHOD'] !== 'POST') {
    header('Allow: POST');
    antwort(405, array('error' => 'POST only'));
}
// Gegen untergeschobene Anfragen fremder Seiten (CSRF): Einen eigenen Header kann eine fremde Seite nur mit
// CORS-Freigabe setzen, die es hier nicht gibt. Schickt der Browser Fetch-Metadaten mit, muessen sie passen.
if (!isset($_SERVER['HTTP_X_NAS_OWL']) || $_SERVER['HTTP_X_NAS_OWL'] !== '1') {
    antwort(403, array('error' => 'header X-NAS-Owl missing'));
}
if (isset($_SERVER['HTTP_SEC_FETCH_SITE']) && $_SERVER['HTTP_SEC_FETCH_SITE'] !== 'same-origin') {
    antwort(403, array('error' => 'same-origin requests only'));
}

$ein = json_decode((string) file_get_contents('php://input', false, null, 0, 1024), true);
if (!is_array($ein)) {
    antwort(400, array('error' => 'body is not a JSON object'));
}
$erlaubt = array(
    'interval_s' => array(60, 120, 300, 600, 900),
    'smart_min_age_s' => array(600, 900, 1800, 3600, 7200),
    'mdns' => array(0, 1),
);
if (count($ein) !== count($erlaubt)) {
    antwort(400, array('error' => 'expected exactly interval_s, smart_min_age_s and mdns'));
}
$zeilen = '';
foreach ($erlaubt as $schluessel => $werte) {
    if (!array_key_exists($schluessel, $ein) || !in_array($ein[$schluessel], $werte, true)) {
        antwort(400, array('error' => 'invalid value: ' . $schluessel));
    }
    $zeilen .= $schluessel . '=' . $ein[$schluessel] . "\n";
}

// collect.sh liegt im App-Ordner ueber web/ (__DIR__ ist der echte Pfad, Symlinks aufgeloest).
// Befehl als Liste: keine Shell dazwischen, keine Eingabe in der Befehlszeile.
$prozess = proc_open(
    array('/bin/sh', dirname(__DIR__) . '/collect.sh', '--settings'),
    array(0 => array('pipe', 'r'), 1 => array('file', '/dev/null', 'w'), 2 => array('file', '/dev/null', 'w')),
    $rohre
);
if (!is_resource($prozess)) {
    antwort(500, array('error' => 'collect.sh could not be started'));
}
fwrite($rohre[0], $zeilen);
fclose($rohre[0]);
if (proc_close($prozess) !== 0) {
    antwort(500, array('error' => 'not saved, see /tmp/nas_owl.d/log'));
}
antwort(200, array('ok' => true));
