"""
Gabarits (modèles de fichiers) du constructeur de projets web de Crix : CSS, JavaScript et PHP.

Tout ce qui est ici est écrit À LA MAIN et testé (php -l, serveur PHP réel, SQLite) : le modèle d'IA n'écrit jamais le code PHP
ni le SQL, il ne fournit que des textes (slogan, descriptions). Résultat : un site qui fonctionne, pas un site « probablement bon ».

Compatible PHP 7.4 et plus récent, MySQL / MariaDB (hébergement) et SQLite (démonstration locale sans rien installer).
"""

# ---------------------------------------------------------------------------
# CSS : variables de couleur en tête (ajoutées par fabrique.py), puis la feuille de style
# ---------------------------------------------------------------------------

CSS = r"""
/* ====== Base ====== */
*,*::before,*::after{box-sizing:border-box}
html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text);line-height:1.65;min-height:100vh;display:flex;flex-direction:column}
main{flex:1}
img{max-width:100%;display:block}
a{color:var(--primary);text-decoration:none}
a:hover{text-decoration:underline}
h1,h2,h3{line-height:1.2;margin:0 0 .6em;letter-spacing:-.01em}
h1{font-size:clamp(2rem,5vw,3.4rem)}
h2{font-size:clamp(1.5rem,3vw,2.2rem)}
h3{font-size:1.15rem}
p{margin:0 0 1em}
.muted{color:var(--muted)}
.container{width:min(1120px,92%);margin-inline:auto}
.section{padding:clamp(3rem,7vw,5.5rem) 0}
.section.alt{background:var(--surface)}
.section-title{text-align:center;max-width:680px;margin:0 auto 2.5rem}
.skip{position:absolute;left:-999px;top:0;background:var(--primary);color:#fff;padding:.6rem 1rem;z-index:100}
.skip:focus{left:0}
:focus-visible{outline:3px solid var(--secondary);outline-offset:2px}

/* ====== En-tête ====== */
.site-header{position:sticky;top:0;z-index:50;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--border);transition:box-shadow .25s}
.site-header.scrolled{box-shadow:0 6px 24px rgba(0,0,0,.25)}
.nav-wrap{display:flex;align-items:center;justify-content:space-between;gap:1rem;min-height:68px}
.brand{font-weight:800;font-size:1.25rem;color:var(--text);display:flex;align-items:center;gap:.55rem}
.brand:hover{text-decoration:none}
.brand-mark{width:34px;height:34px;border-radius:10px;background:linear-gradient(135deg,var(--primary),var(--secondary));display:grid;place-items:center;color:#fff;font-weight:800}
nav#nav{display:flex;align-items:center;gap:.4rem}
nav#nav a,nav#nav button.linklike{color:var(--text);padding:.5rem .8rem;border-radius:10px;font-weight:500;background:none;border:0;cursor:pointer;font:inherit}
nav#nav a:hover,nav#nav a[aria-current="page"],nav#nav button.linklike:hover{background:var(--surface);text-decoration:none;color:var(--primary)}
.nav-actions{display:flex;align-items:center;gap:.5rem}
.icon-btn{background:var(--surface);border:1px solid var(--border);color:var(--text);width:40px;height:40px;border-radius:10px;cursor:pointer;font-size:1.05rem}
.icon-btn:hover{border-color:var(--primary)}
#navToggle{display:none}
@media(max-width:860px){
  #navToggle{display:inline-block}
  nav#nav{position:absolute;left:0;right:0;top:68px;flex-direction:column;align-items:stretch;background:var(--bg);border-bottom:1px solid var(--border);padding:.8rem 4%;display:none}
  nav#nav.open{display:flex}
}

/* ====== Boutons ====== */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:.5rem;padding:.8rem 1.4rem;border-radius:12px;font-weight:600;border:2px solid transparent;cursor:pointer;font-size:1rem;transition:transform .15s,box-shadow .2s,background .2s;text-decoration:none!important}
.btn:hover{transform:translateY(-2px)}
.btn-primary{background:linear-gradient(135deg,var(--primary),var(--secondary));color:#fff;box-shadow:0 8px 22px color-mix(in srgb,var(--primary) 40%,transparent)}
.btn-ghost{border-color:var(--border);color:var(--text);background:transparent}
.btn-ghost:hover{border-color:var(--primary);color:var(--primary)}
.btn-danger{background:#dc2626;color:#fff}
.btn-sm{padding:.4rem .8rem;font-size:.88rem;border-radius:9px}

/* ====== Héros ====== */
.hero{position:relative;overflow:hidden;padding:clamp(4rem,10vw,8rem) 0 clamp(3rem,7vw,5.5rem);text-align:center}
.hero::before{content:"";position:absolute;inset:-30% -10% auto -10%;height:120%;background:radial-gradient(60% 60% at 30% 20%,color-mix(in srgb,var(--primary) 32%,transparent),transparent 70%),radial-gradient(50% 50% at 80% 10%,color-mix(in srgb,var(--secondary) 26%,transparent),transparent 70%);z-index:-1;animation:flotte 14s ease-in-out infinite alternate}
@keyframes flotte{to{transform:translateY(24px) scale(1.04)}}
.hero p.lead{font-size:clamp(1.05rem,2vw,1.3rem);color:var(--muted);max-width:640px;margin:0 auto 2rem}
.hero .actions{display:flex;gap:.9rem;justify-content:center;flex-wrap:wrap}
.badge{display:inline-block;padding:.3rem .8rem;border-radius:99px;background:color-mix(in srgb,var(--primary) 16%,transparent);color:var(--primary);font-size:.85rem;font-weight:600;margin-bottom:1.2rem}

/* ====== Cartes ====== */
.grid{display:grid;gap:1.4rem}
.grid.cards{grid-template-columns:repeat(auto-fill,minmax(250px,1fr))}
.card{background:var(--surface);border:1px solid var(--border);border-radius:18px;padding:1.6rem;transition:transform .2s,border-color .2s,box-shadow .2s;overflow:hidden}
.card:hover{transform:translateY(-4px);border-color:var(--primary);box-shadow:0 14px 34px rgba(0,0,0,.22)}
.card .icon{width:50px;height:50px;border-radius:14px;background:color-mix(in srgb,var(--primary) 16%,transparent);display:grid;place-items:center;font-size:1.5rem;margin-bottom:1rem}
.card img.cover{margin:-1.6rem -1.6rem 1.1rem;width:calc(100% + 3.2rem);max-width:none;height:180px;object-fit:cover}
.price{font-weight:800;color:var(--secondary);font-size:1.15rem}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1rem;text-align:center}
.stat strong{display:block;font-size:2.2rem;color:var(--primary)}
.cta-band{text-align:center;background:linear-gradient(135deg,color-mix(in srgb,var(--primary) 22%,var(--surface)),color-mix(in srgb,var(--secondary) 18%,var(--surface)));border:1px solid var(--border);border-radius:24px;padding:clamp(2rem,5vw,3.5rem)}
.two-col{display:grid;grid-template-columns:1fr 1fr;gap:2.5rem;align-items:center}
@media(max-width:800px){.two-col{grid-template-columns:1fr}}
.values{list-style:none;padding:0;margin:0;display:grid;gap:1rem}
.values li{padding:1rem 1.2rem;border-left:4px solid var(--primary);background:var(--surface);border-radius:0 12px 12px 0}

/* ====== Formulaires ====== */
.form-card{max-width:520px;margin:0 auto;background:var(--surface);border:1px solid var(--border);border-radius:20px;padding:clamp(1.4rem,4vw,2.2rem);box-shadow:0 18px 44px rgba(0,0,0,.2)}
.form-card.wide{max-width:760px}
.field{margin-bottom:1.1rem}
label{display:block;font-weight:600;margin-bottom:.35rem;font-size:.95rem}
input[type=text],input[type=email],input[type=password],input[type=number],input[type=date],input[type=url],textarea,select{width:100%;padding:.75rem .9rem;border-radius:11px;border:1.5px solid var(--border);background:var(--bg);color:var(--text);font:inherit;transition:border-color .2s,box-shadow .2s}
input:focus,textarea:focus,select:focus{outline:none;border-color:var(--primary);box-shadow:0 0 0 4px color-mix(in srgb,var(--primary) 22%,transparent)}
textarea{min-height:130px;resize:vertical}
.field.invalid input,.field.invalid textarea{border-color:#ef4444}
.field-error{color:#ef4444;font-size:.85rem;margin-top:.3rem;min-height:1em}
.pass-wrap{position:relative}
.pass-wrap .toggle-pass{position:absolute;right:.5rem;top:50%;transform:translateY(-50%);background:none;border:0;color:var(--muted);cursor:pointer;padding:.3rem}
.hp{position:absolute;left:-9999px;opacity:0;height:0;overflow:hidden}
.check{display:flex;align-items:center;gap:.6rem}
.check input{width:auto}

/* ====== Messages ====== */
.flash-zone{position:fixed;top:78px;right:1rem;z-index:80;display:grid;gap:.6rem;max-width:min(420px,92vw)}
.flash{padding:.85rem 1.1rem;border-radius:12px;color:#fff;background:#16a34a;box-shadow:0 10px 28px rgba(0,0,0,.3);cursor:pointer;animation:entre .35s}
.flash.error{background:#dc2626}
.flash.info{background:#2563eb}
@keyframes entre{from{opacity:0;transform:translateX(24px)}}

/* ====== Administration ====== */
.admin-nav{display:flex;flex-wrap:wrap;gap:.5rem;margin:0 0 1.6rem;padding:.6rem;background:var(--surface);border:1px solid var(--border);border-radius:14px}
.admin-nav a{padding:.45rem .9rem;border-radius:9px;color:var(--text);font-weight:500}
.admin-nav a:hover,.admin-nav a.actif{background:var(--primary);color:#fff;text-decoration:none}
.table-wrap{overflow-x:auto;border:1px solid var(--border);border-radius:14px;background:var(--surface)}
table{width:100%;border-collapse:collapse;min-width:520px}
th,td{padding:.75rem 1rem;text-align:left;border-bottom:1px solid var(--border);vertical-align:top}
th{font-size:.8rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
tr:last-child td{border-bottom:0}
tr:hover td{background:color-mix(in srgb,var(--primary) 6%,transparent)}
td.actions{white-space:nowrap}
td.actions form{display:inline}
.pill{display:inline-block;padding:.15rem .6rem;border-radius:99px;font-size:.78rem;font-weight:700;background:color-mix(in srgb,var(--primary) 18%,transparent);color:var(--primary)}
.pill.warn{background:color-mix(in srgb,var(--secondary) 22%,transparent);color:var(--secondary)}
.page-head{display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;margin-bottom:1.4rem}

/* ====== Pied de page ====== */
.site-footer{border-top:1px solid var(--border);padding:2.5rem 0 1.5rem;background:var(--surface);margin-top:2rem}
.footer-grid{display:grid;grid-template-columns:2fr 1fr 1fr;gap:2rem}
@media(max-width:700px){.footer-grid{grid-template-columns:1fr}}
.site-footer ul{list-style:none;padding:0;margin:0;display:grid;gap:.4rem}
.site-footer small{display:block;margin-top:2rem;color:var(--muted)}
.empty{text-align:center;padding:3rem 1rem;color:var(--muted)}

/* ====== Apparition au défilement ====== */
.reveal{opacity:0;transform:translateY(22px);transition:opacity .7s ease,transform .7s ease}
.reveal.visible{opacity:1;transform:none}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.reveal{opacity:1;transform:none}}
"""

# ---------------------------------------------------------------------------
# JavaScript : menu mobile, thème clair/sombre, validation des formulaires, confirmations, animations
# ---------------------------------------------------------------------------

JS = r"""/* Interactions du site : menu mobile, thème, formulaires, confirmations, animations. Aucune bibliothèque externe. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  /* Thème clair / sombre (mémorisé dans le navigateur) */
  var racine = document.documentElement;
  try { var sauve = localStorage.getItem('theme'); if (sauve) racine.setAttribute('data-theme', sauve); } catch (e) {}
  var bouton = $('#themeToggle');
  function icone() { if (bouton) bouton.textContent = racine.getAttribute('data-theme') === 'light' ? '🌙' : '☀️'; }
  icone();
  if (bouton) bouton.addEventListener('click', function () {
    var suivant = racine.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    racine.setAttribute('data-theme', suivant);
    try { localStorage.setItem('theme', suivant); } catch (e) {}
    icone();
  });

  /* Menu mobile */
  var nav = $('#nav'), burger = $('#navToggle');
  if (nav && burger) {
    burger.addEventListener('click', function () {
      var ouvert = nav.classList.toggle('open');
      burger.setAttribute('aria-expanded', ouvert ? 'true' : 'false');
    });
    $$('#nav a').forEach(function (a) { a.addEventListener('click', function () { nav.classList.remove('open'); }); });
  }

  /* Ombre de l'en-tête au défilement */
  var entete = $('.site-header');
  function surDefilement() { if (entete) entete.classList.toggle('scrolled', window.scrollY > 8); }
  window.addEventListener('scroll', surDefilement, { passive: true }); surDefilement();

  /* Apparition des blocs au défilement */
  var blocs = $$('.reveal');
  if ('IntersectionObserver' in window) {
    var obs = new IntersectionObserver(function (entrees) {
      entrees.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('visible'); obs.unobserve(e.target); } });
    }, { threshold: 0.12 });
    blocs.forEach(function (b) { obs.observe(b); });
  } else { blocs.forEach(function (b) { b.classList.add('visible'); }); }

  /* Compteurs animés : <strong data-count="120"> */
  $$('[data-count]').forEach(function (el) {
    var cible = parseInt(el.getAttribute('data-count'), 10) || 0, debut = null;
    function pas(t) { if (!debut) debut = t; var p = Math.min((t - debut) / 1200, 1); el.textContent = Math.round(cible * p).toLocaleString('fr-FR'); if (p < 1) requestAnimationFrame(pas); }
    if ('IntersectionObserver' in window) {
      var o = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { requestAnimationFrame(pas); o.disconnect(); } }); o.observe(el);
    } else { el.textContent = cible; }
  });

  /* Validation des formulaires (<form data-validate>) : messages en français, sous chaque champ */
  function messageErreur(champ) {
    var v = champ.validity, etiquette = champ.getAttribute('data-label') || 'Ce champ';
    if (v.valueMissing) return etiquette + ' est obligatoire.';
    if (v.typeMismatch) return champ.type === 'email' ? 'Adresse email invalide.' : 'Valeur invalide.';
    if (v.tooShort) return etiquette + ' doit contenir au moins ' + champ.minLength + ' caractères.';
    if (v.rangeUnderflow || v.rangeOverflow) return 'Valeur hors limites.';
    if (v.patternMismatch) return champ.getAttribute('data-pattern-msg') || 'Format invalide.';
    return '';
  }
  function verifierChamp(champ) {
    var zone = champ.closest('.field'); if (!zone) return true;
    var msg = champ.checkValidity() ? '' : messageErreur(champ);
    var cible = $('.field-error', zone); if (cible) cible.textContent = msg;
    zone.classList.toggle('invalid', !!msg);
    return !msg;
  }
  $$('form[data-validate]').forEach(function (f) {
    f.setAttribute('novalidate', 'novalidate');
    $$('input,textarea,select', f).forEach(function (c) {
      c.addEventListener('blur', function () { verifierChamp(c); });
      c.addEventListener('input', function () { if (c.closest('.field') && c.closest('.field').classList.contains('invalid')) verifierChamp(c); });
    });
    var confirmation = $('[name="confirmation"]', f), mdp = $('[name="mot_de_passe"]', f);
    f.addEventListener('submit', function (ev) {
      var ok = true, premier = null;
      $$('input,textarea,select', f).forEach(function (c) { if (c.type !== 'hidden' && !verifierChamp(c)) { ok = false; premier = premier || c; } });
      if (confirmation && mdp && confirmation.value !== mdp.value) {
        var z = confirmation.closest('.field'); $('.field-error', z).textContent = 'Les mots de passe ne correspondent pas.'; z.classList.add('invalid'); ok = false; premier = premier || confirmation;
      }
      if (!ok) { ev.preventDefault(); if (premier) premier.focus(); }
    });
  });

  /* Afficher / masquer le mot de passe */
  $$('.toggle-pass').forEach(function (b) {
    b.addEventListener('click', function () {
      var champ = $('input', b.parentNode); if (!champ) return;
      champ.type = champ.type === 'password' ? 'text' : 'password';
      b.textContent = champ.type === 'password' ? '👁' : '🙈';
    });
  });

  /* Confirmation avant suppression : <form data-confirm="Supprimer ?"> */
  $$('form[data-confirm]').forEach(function (f) {
    f.addEventListener('submit', function (ev) { if (!window.confirm(f.getAttribute('data-confirm'))) ev.preventDefault(); });
  });

  /* Messages flash : disparaissent seuls, ou au clic */
  $$('.flash').forEach(function (m) {
    m.addEventListener('click', function () { m.remove(); });
    setTimeout(function () { if (m.parentNode) m.remove(); }, 6500);
  });
})();
"""

# ---------------------------------------------------------------------------
# PHP : socle commun (configuration, base de données, sécurité, authentification, CRUD d'administration)
# ---------------------------------------------------------------------------

CONFIG_PHP = r"""<?php
/**
 * Configuration du site « __NOM__ ».
 * Pour la production : NE MODIFIE PAS ce fichier, copie config.local.php.example en config.local.php et mets-y tes vrais identifiants.
 */
$local = __DIR__ . '/config.local.php';
if (is_file($local)) {
    require $local;
}
defined('APP_NAME')   || define('APP_NAME', '__NOM__');
defined('APP_SLUG')   || define('APP_SLUG', '__SLUG__');
defined('APP_DEBUG')  || define('APP_DEBUG', false);          // true = affiche les erreurs (jamais en production)
defined('APP_CURRENCY') || define('APP_CURRENCY', '__DEVISE__');
defined('DB_DRIVER')  || define('DB_DRIVER', getenv('DB_DRIVER') ?: 'mysql');   // 'mysql' (hébergement, XAMPP) ou 'sqlite' (démonstration)
defined('DB_HOST')    || define('DB_HOST', 'localhost');
defined('DB_NAME')    || define('DB_NAME', '__SLUG_DB__');
defined('DB_USER')    || define('DB_USER', 'root');
defined('DB_PASS')    || define('DB_PASS', '');

ini_set('display_errors', APP_DEBUG ? '1' : '0');
error_reporting(APP_DEBUG ? E_ALL : (E_ALL & ~E_DEPRECATED & ~E_NOTICE));
date_default_timezone_set('__FUSEAU__');
"""

CONFIG_LOCAL_EXEMPLE = r"""<?php
// Copie ce fichier en « config.local.php » puis remplis TES identifiants (ne le publie jamais sur GitHub).
define('DB_DRIVER', 'mysql');
define('DB_HOST', 'localhost');
define('DB_NAME', '__SLUG_DB__');
define('DB_USER', 'root');        // sur un hébergement : l'utilisateur MySQL créé dans cPanel
define('DB_PASS', '');            // sur un hébergement : son mot de passe
define('APP_DEBUG', false);
"""

BOOTSTRAP_PHP = r"""<?php
require_once __DIR__ . '/config.php';
require_once __DIR__ . '/db.php';
require_once __DIR__ . '/functions.php';
"""

DB_PHP = r"""<?php
/** Connexion PDO (requêtes préparées partout : aucune injection SQL possible depuis les formulaires). */
function db()
{
    static $pdo = null;
    if ($pdo !== null) {
        return $pdo;
    }
    $options = [
        PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES   => false,
    ];
    try {
        if (DB_DRIVER === 'sqlite') {
            $dossier = dirname(__DIR__) . '/data';
            if (!is_dir($dossier)) {
                mkdir($dossier, 0755, true);
            }
            $fichier = $dossier . '/app.sqlite';
            $neuf = !is_file($fichier);
            $pdo = new PDO('sqlite:' . $fichier, null, null, $options);
            $pdo->exec('PRAGMA foreign_keys = ON');
            if ($neuf) {                                   // première utilisation : création des tables
                $pdo->exec(file_get_contents(dirname(__DIR__) . '/database/schema.sqlite.sql'));
            }
        } else {
            $pdo = new PDO('mysql:host=' . DB_HOST . ';dbname=' . DB_NAME . ';charset=utf8mb4', DB_USER, DB_PASS, $options);
        }
    } catch (PDOException $e) {
        http_response_code(500);
        exit(APP_DEBUG ? htmlspecialchars($e->getMessage()) : 'Connexion à la base de données impossible. Vérifie includes/config.local.php (voir README.md).');
    }
    return $pdo;
}
"""

FUNCTIONS_PHP = r"""<?php
/** Fonctions communes : sécurité (CSRF, échappement, sessions), messages flash, authentification, outils d'administration. */

if (session_status() === PHP_SESSION_NONE) {
    $https = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off');
    session_set_cookie_params(['lifetime' => 0, 'path' => '/', 'secure' => $https, 'httponly' => true, 'samesite' => 'Lax']);
    session_name('sid_' . preg_replace('/\W+/', '', APP_SLUG));
    session_start();
}
if (!headers_sent()) {
    header('X-Frame-Options: SAMEORIGIN');
    header('X-Content-Type-Options: nosniff');
    header('Referrer-Policy: strict-origin-when-cross-origin');
}

/** Échappe une valeur avant de l'afficher (protège contre les failles XSS). */
function e($valeur)
{
    return htmlspecialchars((string)$valeur, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

/** Dossier de base du site (fonctionne à la racine d'un domaine comme dans un sous-dossier). */
function base_url()
{
    static $base = null;
    if ($base === null) {
        $dossier = str_replace('\\', '/', dirname($_SERVER['SCRIPT_NAME'] ?? ''));
        $base = rtrim(preg_replace('#/admin$#', '', rtrim($dossier, '/')), '/');
    }
    return $base;
}

function url($chemin = '')
{
    return base_url() . '/' . ltrim($chemin, '/');
}

function redirect($chemin)
{
    header('Location: ' . url($chemin));
    exit;
}

function redirect_self()
{
    header('Location: ' . strtok($_SERVER['REQUEST_URI'], '?'));
    exit;
}

/** Messages flash : flash('Bravo') pour en ajouter, flash() pour les lire (une seule fois). */
function flash($message = null, $type = 'success')
{
    if ($message !== null) {
        $_SESSION['flash'][] = ['m' => $message, 't' => $type];
        return null;
    }
    $liste = $_SESSION['flash'] ?? [];
    unset($_SESSION['flash']);
    return $liste;
}

function csrf_token()
{
    if (empty($_SESSION['csrf'])) {
        $_SESSION['csrf'] = bin2hex(random_bytes(32));
    }
    return $_SESSION['csrf'];
}

function csrf_field()
{
    return '<input type="hidden" name="csrf" value="' . e(csrf_token()) . '">';
}

function csrf_check()
{
    $jeton = $_POST['csrf'] ?? '';
    if (!is_string($jeton) || !hash_equals($_SESSION['csrf'] ?? '', $jeton)) {
        http_response_code(419);
        exit('Session expirée : recharge la page et réessaie.');
    }
}

/* ---------- Authentification ---------- */

function current_user()
{
    static $utilisateur = false;
    if ($utilisateur === false) {
        $utilisateur = null;
        if (!empty($_SESSION['uid'])) {
            $requete = db()->prepare('SELECT id, nom, email, role FROM users WHERE id = ?');
            $requete->execute([(int)$_SESSION['uid']]);
            $utilisateur = $requete->fetch() ?: null;
        }
    }
    return $utilisateur;
}

function require_login()
{
    $utilisateur = current_user();
    if (!$utilisateur) {
        flash('Connecte-toi pour accéder à cette page.', 'info');
        redirect('login.php');
    }
    return $utilisateur;
}

function require_admin()
{
    $utilisateur = require_login();
    if ($utilisateur['role'] !== 'admin') {
        http_response_code(403);
        exit('Accès réservé aux administrateurs.');
    }
    return $utilisateur;
}

function login_user($id)
{
    session_regenerate_id(true);            // évite la fixation de session
    $_SESSION['uid'] = (int)$id;
}

function logout_user()
{
    $_SESSION = [];
    if (ini_get('session.use_cookies')) {
        $p = session_get_cookie_params();
        setcookie(session_name(), '', time() - 42000, $p['path'], $p['domain'], $p['secure'], $p['httponly']);
    }
    session_destroy();
}

function client_ip()
{
    return substr((string)($_SERVER['REMOTE_ADDR'] ?? '0.0.0.0'), 0, 45);
}

/** Anti-force brute : plus de 8 échecs en 15 minutes pour la même adresse IP = connexion bloquée un moment. */
function trop_de_tentatives()
{
    $limite = date('Y-m-d H:i:s', time() - 900);
    $requete = db()->prepare('SELECT COUNT(*) FROM tentatives WHERE ip = ? AND cree_le >= ?');
    $requete->execute([client_ip(), $limite]);
    return (int)$requete->fetchColumn() >= 8;
}

function noter_echec()
{
    $requete = db()->prepare('INSERT INTO tentatives (ip, cree_le) VALUES (?, ?)');
    $requete->execute([client_ip(), date('Y-m-d H:i:s')]);
}

/* ---------- Validation et CRUD d'administration ---------- */

/** Valide une valeur selon son type (texte, long, nombre, entier, date, email, booleen, image). Renvoie la valeur nettoyée ou null. */
function champ_valider(array $def, $brut, &$erreur)
{
    $valeur = is_string($brut) ? trim($brut) : $brut;
    if ($def['type'] === 'booleen') {
        return $brut ? 1 : 0;
    }
    if ($valeur === '' || $valeur === null) {
        if (!empty($def['requis'])) {
            $erreur = $def['label'] . ' est obligatoire.';
        }
        return null;
    }
    switch ($def['type']) {
        case 'email':
            if (!filter_var($valeur, FILTER_VALIDATE_EMAIL)) { $erreur = 'Adresse email invalide.'; return null; }
            return mb_substr($valeur, 0, 190);
        case 'nombre':
            $valeur = str_replace([' ', ','], ['', '.'], $valeur);
            if (!is_numeric($valeur)) { $erreur = $def['label'] . ' doit être un nombre.'; return null; }
            return (float)$valeur;
        case 'entier':
            if (!preg_match('/^-?\d{1,9}$/', $valeur)) { $erreur = $def['label'] . ' doit être un nombre entier.'; return null; }
            return (int)$valeur;
        case 'date':
            if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', $valeur)) { $erreur = 'Date invalide (format AAAA-MM-JJ).'; return null; }
            return $valeur;
        case 'image':
            if (!filter_var($valeur, FILTER_VALIDATE_URL) || !preg_match('#^https?://#i', $valeur)) { $erreur = 'Adresse de l\'image invalide (http ou https).'; return null; }
            return mb_substr($valeur, 0, 500);
        case 'long':
            return mb_substr($valeur, 0, 5000);
        default:
            return mb_substr($valeur, 0, 255);
    }
}

function champ_input($nom, array $def, $valeur, $erreur = '')
{
    $id = 'f_' . $nom;
    $html = '<div class="field' . ($erreur ? ' invalid' : '') . '">';
    if ($def['type'] === 'booleen') {
        $html .= '<label class="check"><input type="checkbox" id="' . e($id) . '" name="' . e($nom) . '" value="1"' . ($valeur ? ' checked' : '') . '> ' . e($def['label']) . '</label>';
    } else {
        $html .= '<label for="' . e($id) . '">' . e($def['label']) . (!empty($def['requis']) ? ' *' : '') . '</label>';
        $requis = !empty($def['requis']) ? ' required' : '';
        $etiquette = ' data-label="' . e($def['label']) . '"';
        if ($def['type'] === 'long') {
            $html .= '<textarea id="' . e($id) . '" name="' . e($nom) . '"' . $requis . $etiquette . '>' . e($valeur) . '</textarea>';
        } else {
            $types = ['email' => 'email', 'nombre' => 'number', 'entier' => 'number', 'date' => 'date', 'image' => 'url'];
            $type = $types[$def['type']] ?? 'text';
            $pas = $def['type'] === 'nombre' ? ' step="any"' : '';
            $html .= '<input type="' . $type . '" id="' . e($id) . '" name="' . e($nom) . '" value="' . e($valeur) . '"' . $pas . $requis . $etiquette . ($type === 'text' ? ' maxlength="255"' : '') . '>';
        }
    }
    return $html . '<div class="field-error">' . e($erreur) . '</div></div>';
}

/**
 * Page d'administration complète (liste + ajout + modification + suppression) pour une table.
 * $table et les noms de colonnes viennent du code (jamais de l'utilisateur) ; les valeurs passent par des requêtes préparées.
 */
function crud_page($table, $titre, array $champs)
{
    $pdo = db();
    $id = isset($_GET['edit']) ? (int)$_GET['edit'] : 0;
    $valeurs = [];
    $erreurs = [];
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        csrf_check();
        if (($_POST['action'] ?? '') === 'delete') {
            $requete = $pdo->prepare("DELETE FROM `$table` WHERE id = ?");
            $requete->execute([(int)($_POST['id'] ?? 0)]);
            flash('Élément supprimé.');
            redirect_self();
        }
        $id = (int)($_POST['id'] ?? 0);
        $donnees = [];
        foreach ($champs as $nom => $def) {
            $erreur = null;
            $donnees[$nom] = champ_valider($def, $_POST[$nom] ?? null, $erreur);
            $valeurs[$nom] = $_POST[$nom] ?? '';
            if ($erreur) {
                $erreurs[$nom] = $erreur;
            }
        }
        if (!$erreurs) {
            $noms = array_keys($champs);
            if ($id) {
                $affectations = implode(', ', array_map(function ($n) { return "`$n` = ?"; }, $noms));
                $requete = $pdo->prepare("UPDATE `$table` SET $affectations WHERE id = ?");
                $requete->execute(array_merge(array_values($donnees), [$id]));
                flash('Modifications enregistrées.');
            } else {
                $colonnes = implode(', ', array_map(function ($n) { return "`$n`"; }, $noms));
                $marques = implode(', ', array_fill(0, count($noms), '?'));
                $requete = $pdo->prepare("INSERT INTO `$table` ($colonnes) VALUES ($marques)");
                $requete->execute(array_values($donnees));
                flash('Élément ajouté.');
            }
            redirect_self();
        }
    } elseif ($id) {
        $requete = $pdo->prepare("SELECT * FROM `$table` WHERE id = ?");
        $requete->execute([$id]);
        $valeurs = $requete->fetch() ?: [];
        if (!$valeurs) {
            $id = 0;
        }
    }
    $lignes = $pdo->query("SELECT * FROM `$table` ORDER BY id DESC LIMIT 200")->fetchAll();
    ?>
    <section class="section"><div class="container">
        <?php admin_nav(); ?>
        <div class="page-head"><h1 style="font-size:1.8rem;margin:0"><?= e($titre) ?></h1><span class="pill"><?= count($lignes) ?> élément(s)</span></div>
        <div class="form-card wide reveal" style="margin-bottom:2rem">
            <h2 style="font-size:1.2rem"><?= $id ? 'Modifier' : 'Ajouter' ?></h2>
            <form method="post" data-validate>
                <?= csrf_field() ?>
                <input type="hidden" name="id" value="<?= (int)$id ?>">
                <?php foreach ($champs as $nom => $def) { echo champ_input($nom, $def, $valeurs[$nom] ?? '', $erreurs[$nom] ?? ''); } ?>
                <button class="btn btn-primary" type="submit"><?= $id ? 'Enregistrer' : 'Ajouter' ?></button>
                <?php if ($id) { ?><a class="btn btn-ghost" href="<?= e(strtok($_SERVER['REQUEST_URI'], '?')) ?>">Annuler</a><?php } ?>
            </form>
        </div>
        <?php if (!$lignes) { ?>
            <p class="empty">Rien pour le moment. Utilise le formulaire ci-dessus pour ajouter le premier élément.</p>
        <?php } else { ?>
        <div class="table-wrap"><table>
            <thead><tr><th>#</th><?php foreach ($champs as $def) { echo '<th>' . e($def['label']) . '</th>'; } ?><th></th></tr></thead>
            <tbody>
            <?php foreach ($lignes as $ligne) { ?>
                <tr><td><?= (int)$ligne['id'] ?></td>
                <?php foreach ($champs as $nom => $def) {
                    $v = $ligne[$nom] ?? '';
                    if ($def['type'] === 'booleen') { $v = $v ? 'Oui' : 'Non'; }
                    echo '<td>' . e(mb_strlen((string)$v) > 70 ? mb_substr((string)$v, 0, 70) . '…' : $v) . '</td>';
                } ?>
                <td class="actions">
                    <a class="btn btn-ghost btn-sm" href="?edit=<?= (int)$ligne['id'] ?>">Modifier</a>
                    <form method="post" data-confirm="Supprimer définitivement cet élément ?"><?= csrf_field() ?><input type="hidden" name="action" value="delete"><input type="hidden" name="id" value="<?= (int)$ligne['id'] ?>"><button class="btn btn-danger btn-sm" type="submit">Supprimer</button></form>
                </td></tr>
            <?php } ?>
            </tbody>
        </table></div>
        <?php } ?>
    </div></section>
    <?php
}
"""

# ---------------------------------------------------------------------------
# Pages d'authentification et d'administration
# ---------------------------------------------------------------------------

REGISTER_PHP = r"""<?php
require __DIR__ . '/includes/bootstrap.php';
if (current_user()) { redirect('dashboard.php'); }
$titre = 'Inscription';
$erreurs = [];
$nom = $email = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $nom = trim((string)($_POST['nom'] ?? ''));
    $email = strtolower(trim((string)($_POST['email'] ?? '')));
    $mdp = (string)($_POST['mot_de_passe'] ?? '');
    $conf = (string)($_POST['confirmation'] ?? '');
    if (mb_strlen($nom) < 2 || mb_strlen($nom) > 80) { $erreurs['nom'] = 'Le nom doit contenir entre 2 et 80 caractères.'; }
    if (!filter_var($email, FILTER_VALIDATE_EMAIL)) { $erreurs['email'] = 'Adresse email invalide.'; }
    if (strlen($mdp) < 8) { $erreurs['mot_de_passe'] = 'Le mot de passe doit contenir au moins 8 caractères.'; }
    if ($mdp !== $conf) { $erreurs['confirmation'] = 'Les mots de passe ne correspondent pas.'; }
    if (!$erreurs) {
        $requete = db()->prepare('SELECT id FROM users WHERE email = ?');
        $requete->execute([$email]);
        if ($requete->fetch()) {
            $erreurs['email'] = 'Cette adresse est déjà utilisée.';
        } else {
            $role = ((int)db()->query('SELECT COUNT(*) FROM users')->fetchColumn() === 0) ? 'admin' : 'user';   // le premier inscrit est administrateur
            $requete = db()->prepare('INSERT INTO users (nom, email, mot_de_passe, role, cree_le) VALUES (?, ?, ?, ?, ?)');
            $requete->execute([$nom, $email, password_hash($mdp, PASSWORD_DEFAULT), $role, date('Y-m-d H:i:s')]);
            login_user((int)db()->lastInsertId());
            flash($role === 'admin' ? 'Compte créé : tu es administrateur du site.' : 'Bienvenue ! Ton compte est créé.');
            redirect('dashboard.php');
        }
    }
}
require __DIR__ . '/includes/header.php';
?>
<section class="section"><div class="container">
  <div class="form-card reveal">
    <h1 style="font-size:1.9rem">Créer un compte</h1>
    <p class="muted">Rejoins <?= e(APP_NAME) ?> en quelques secondes.</p>
    <form method="post" data-validate>
      <?= csrf_field() ?>
      <div class="field<?= isset($erreurs['nom']) ? ' invalid' : '' ?>"><label for="nom">Nom complet</label><input type="text" id="nom" name="nom" value="<?= e($nom) ?>" required minlength="2" maxlength="80" data-label="Le nom" autocomplete="name"><div class="field-error"><?= e($erreurs['nom'] ?? '') ?></div></div>
      <div class="field<?= isset($erreurs['email']) ? ' invalid' : '' ?>"><label for="email">Email</label><input type="email" id="email" name="email" value="<?= e($email) ?>" required data-label="L'email" autocomplete="email"><div class="field-error"><?= e($erreurs['email'] ?? '') ?></div></div>
      <div class="field<?= isset($erreurs['mot_de_passe']) ? ' invalid' : '' ?>"><label for="mot_de_passe">Mot de passe</label><div class="pass-wrap"><input type="password" id="mot_de_passe" name="mot_de_passe" required minlength="8" data-label="Le mot de passe" autocomplete="new-password"><button type="button" class="toggle-pass" aria-label="Afficher le mot de passe">👁</button></div><div class="field-error"><?= e($erreurs['mot_de_passe'] ?? '') ?></div></div>
      <div class="field<?= isset($erreurs['confirmation']) ? ' invalid' : '' ?>"><label for="confirmation">Confirmer le mot de passe</label><input type="password" id="confirmation" name="confirmation" required data-label="La confirmation" autocomplete="new-password"><div class="field-error"><?= e($erreurs['confirmation'] ?? '') ?></div></div>
      <button class="btn btn-primary" type="submit" style="width:100%">S'inscrire</button>
    </form>
    <p class="muted" style="margin-top:1rem;text-align:center">Déjà un compte ? <a href="<?= e(url('login.php')) ?>">Se connecter</a></p>
  </div>
</div></section>
<?php require __DIR__ . '/includes/footer.php'; ?>
"""

LOGIN_PHP = r"""<?php
require __DIR__ . '/includes/bootstrap.php';
if (current_user()) { redirect('dashboard.php'); }
$titre = 'Connexion';
$erreur = '';
$email = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $email = strtolower(trim((string)($_POST['email'] ?? '')));
    $mdp = (string)($_POST['mot_de_passe'] ?? '');
    if (trop_de_tentatives()) {
        $erreur = 'Trop de tentatives. Réessaie dans quelques minutes.';
    } else {
        $requete = db()->prepare('SELECT id, mot_de_passe FROM users WHERE email = ?');
        $requete->execute([$email]);
        $utilisateur = $requete->fetch();
        if ($utilisateur && password_verify($mdp, $utilisateur['mot_de_passe'])) {
            if (password_needs_rehash($utilisateur['mot_de_passe'], PASSWORD_DEFAULT)) {
                db()->prepare('UPDATE users SET mot_de_passe = ? WHERE id = ?')->execute([password_hash($mdp, PASSWORD_DEFAULT), $utilisateur['id']]);
            }
            login_user((int)$utilisateur['id']);
            flash('Content de te revoir !');
            redirect('dashboard.php');
        }
        noter_echec();
        $erreur = 'Email ou mot de passe incorrect.';
    }
}
require __DIR__ . '/includes/header.php';
?>
<section class="section"><div class="container">
  <div class="form-card reveal">
    <h1 style="font-size:1.9rem">Connexion</h1>
    <p class="muted">Heureux de te revoir sur <?= e(APP_NAME) ?>.</p>
    <?php if ($erreur) { ?><p class="field-error" role="alert" style="font-size:1rem"><?= e($erreur) ?></p><?php } ?>
    <form method="post" data-validate>
      <?= csrf_field() ?>
      <div class="field"><label for="email">Email</label><input type="email" id="email" name="email" value="<?= e($email) ?>" required data-label="L'email" autocomplete="email"><div class="field-error"></div></div>
      <div class="field"><label for="mot_de_passe">Mot de passe</label><div class="pass-wrap"><input type="password" id="mot_de_passe" name="mot_de_passe" required data-label="Le mot de passe" autocomplete="current-password"><button type="button" class="toggle-pass" aria-label="Afficher le mot de passe">👁</button></div><div class="field-error"></div></div>
      <button class="btn btn-primary" type="submit" style="width:100%">Se connecter</button>
    </form>
    <p class="muted" style="margin-top:1rem;text-align:center">Pas encore de compte ? <a href="<?= e(url('register.php')) ?>">S'inscrire</a></p>
  </div>
</div></section>
<?php require __DIR__ . '/includes/footer.php'; ?>
"""

LOGOUT_PHP = r"""<?php
require __DIR__ . '/includes/bootstrap.php';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    logout_user();
    session_start();
    flash('Tu es déconnecté. À bientôt !', 'info');
}
redirect('index.php');
"""

DASHBOARD_PHP = r"""<?php
require __DIR__ . '/includes/bootstrap.php';
$utilisateur = require_login();
$titre = 'Mon espace';
$erreur = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $ancien = (string)($_POST['ancien'] ?? '');
    $nouveau = (string)($_POST['nouveau'] ?? '');
    $requete = db()->prepare('SELECT mot_de_passe FROM users WHERE id = ?');
    $requete->execute([$utilisateur['id']]);
    $hash = (string)$requete->fetchColumn();
    if (!password_verify($ancien, $hash)) {
        $erreur = 'Le mot de passe actuel est incorrect.';
    } elseif (strlen($nouveau) < 8) {
        $erreur = 'Le nouveau mot de passe doit contenir au moins 8 caractères.';
    } else {
        db()->prepare('UPDATE users SET mot_de_passe = ? WHERE id = ?')->execute([password_hash($nouveau, PASSWORD_DEFAULT), $utilisateur['id']]);
        flash('Mot de passe modifié.');
        redirect('dashboard.php');
    }
}
require __DIR__ . '/includes/header.php';
?>
<section class="section"><div class="container">
  <div class="page-head"><div><h1 style="font-size:2rem">Bonjour <?= e($utilisateur['nom']) ?> 👋</h1><p class="muted">Connecté avec <?= e($utilisateur['email']) ?> · <span class="pill"><?= $utilisateur['role'] === 'admin' ? 'Administrateur' : 'Membre' ?></span></p></div>
    <?php if ($utilisateur['role'] === 'admin') { ?><a class="btn btn-primary" href="<?= e(url('admin/index.php')) ?>">Ouvrir l'administration</a><?php } ?></div>
  <div class="form-card wide reveal">
    <h2 style="font-size:1.2rem">Changer mon mot de passe</h2>
    <?php if ($erreur) { ?><p class="field-error" role="alert" style="font-size:1rem"><?= e($erreur) ?></p><?php } ?>
    <form method="post" data-validate>
      <?= csrf_field() ?>
      <div class="field"><label for="ancien">Mot de passe actuel</label><input type="password" id="ancien" name="ancien" required data-label="Le mot de passe actuel" autocomplete="current-password"><div class="field-error"></div></div>
      <div class="field"><label for="nouveau">Nouveau mot de passe</label><input type="password" id="nouveau" name="nouveau" required minlength="8" data-label="Le nouveau mot de passe" autocomplete="new-password"><div class="field-error"></div></div>
      <button class="btn btn-primary" type="submit">Enregistrer</button>
    </form>
  </div>
</div></section>
<?php require __DIR__ . '/includes/footer.php'; ?>
"""

CONTACT_PHP = r"""<?php
require __DIR__ . '/includes/bootstrap.php';
$titre = 'Contact';
$erreurs = [];
$v = ['nom' => '', 'email' => '', 'sujet' => '', 'message' => ''];
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    if (!empty($_POST['website'])) { redirect('contact.php'); }          // champ piège : seuls les robots le remplissent
    foreach ($v as $cle => $_) { $v[$cle] = trim((string)($_POST[$cle] ?? '')); }
    if (mb_strlen($v['nom']) < 2) { $erreurs['nom'] = 'Indique ton nom.'; }
    if (!filter_var($v['email'], FILTER_VALIDATE_EMAIL)) { $erreurs['email'] = 'Adresse email invalide.'; }
    if (mb_strlen($v['message']) < 10) { $erreurs['message'] = 'Le message doit contenir au moins 10 caractères.'; }
    if (!$erreurs) {
        $requete = db()->prepare('INSERT INTO messages (nom, email, sujet, message, lu, cree_le) VALUES (?, ?, ?, ?, 0, ?)');
        $requete->execute([mb_substr($v['nom'], 0, 80), mb_substr($v['email'], 0, 190), mb_substr($v['sujet'], 0, 150), mb_substr($v['message'], 0, 3000), date('Y-m-d H:i:s')]);
        flash('Message envoyé. Merci, nous te répondons très vite !');
        redirect('contact.php');
    }
}
require __DIR__ . '/includes/header.php';
?>
<section class="section"><div class="container">
  <div class="section-title"><h1>Contact</h1><p class="muted">__CONTACT_TEXTE__</p></div>
  <div class="form-card wide reveal">
    <form method="post" data-validate>
      <?= csrf_field() ?>
      <div class="hp" aria-hidden="true"><label>Ne pas remplir<input type="text" name="website" tabindex="-1" autocomplete="off"></label></div>
      <div class="field<?= isset($erreurs['nom']) ? ' invalid' : '' ?>"><label for="nom">Nom</label><input type="text" id="nom" name="nom" value="<?= e($v['nom']) ?>" required minlength="2" data-label="Le nom"><div class="field-error"><?= e($erreurs['nom'] ?? '') ?></div></div>
      <div class="field<?= isset($erreurs['email']) ? ' invalid' : '' ?>"><label for="email">Email</label><input type="email" id="email" name="email" value="<?= e($v['email']) ?>" required data-label="L'email"><div class="field-error"><?= e($erreurs['email'] ?? '') ?></div></div>
      <div class="field"><label for="sujet">Sujet</label><input type="text" id="sujet" name="sujet" value="<?= e($v['sujet']) ?>" maxlength="150"><div class="field-error"></div></div>
      <div class="field<?= isset($erreurs['message']) ? ' invalid' : '' ?>"><label for="message">Message</label><textarea id="message" name="message" required minlength="10" data-label="Le message"><?= e($v['message']) ?></textarea><div class="field-error"><?= e($erreurs['message'] ?? '') ?></div></div>
      <button class="btn btn-primary" type="submit">Envoyer le message</button>
    </form>
  </div>
</div></section>
<?php require __DIR__ . '/includes/footer.php'; ?>
"""

ADMIN_INDEX_PHP = r"""<?php
require __DIR__ . '/../includes/bootstrap.php';
$utilisateur = require_admin();
$titre = 'Administration';
$compteurs = [];
foreach (__TABLES_PHP__ as $table => $libelle) {
    $compteurs[$libelle] = (int)db()->query("SELECT COUNT(*) FROM `$table`")->fetchColumn();
}
$nonLus = (int)db()->query('SELECT COUNT(*) FROM messages WHERE lu = 0')->fetchColumn();
require __DIR__ . '/../includes/header.php';
?>
<section class="section"><div class="container">
  <?php admin_nav(); ?>
  <div class="page-head"><h1 style="font-size:1.8rem;margin:0">Tableau de bord</h1><span class="pill">Connecté : <?= e($utilisateur['nom']) ?></span></div>
  <div class="grid cards">
    <?php foreach ($compteurs as $libelle => $total) { ?>
      <div class="card reveal"><div class="muted"><?= e($libelle) ?></div><div class="price" style="font-size:2.2rem;color:var(--primary)"><?= $total ?></div></div>
    <?php } ?>
    <div class="card reveal"><div class="muted">Messages non lus</div><div class="price" style="font-size:2.2rem;color:var(--secondary)"><?= $nonLus ?></div><a href="messages.php">Lire les messages →</a></div>
  </div>
</div></section>
<?php require __DIR__ . '/../includes/footer.php'; ?>
"""

ADMIN_MESSAGES_PHP = r"""<?php
require __DIR__ . '/../includes/bootstrap.php';
require_admin();
$titre = 'Messages reçus';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $id = (int)($_POST['id'] ?? 0);
    if (($_POST['action'] ?? '') === 'delete') {
        db()->prepare('DELETE FROM messages WHERE id = ?')->execute([$id]);
        flash('Message supprimé.');
    } else {
        db()->prepare('UPDATE messages SET lu = 1 WHERE id = ?')->execute([$id]);
        flash('Message marqué comme lu.');
    }
    redirect_self();
}
$messages = db()->query('SELECT * FROM messages ORDER BY id DESC LIMIT 200')->fetchAll();
require __DIR__ . '/../includes/header.php';
?>
<section class="section"><div class="container">
  <?php admin_nav(); ?>
  <div class="page-head"><h1 style="font-size:1.8rem;margin:0">Messages reçus</h1><span class="pill"><?= count($messages) ?></span></div>
  <?php if (!$messages) { ?><p class="empty">Aucun message pour le moment.</p><?php } ?>
  <div class="grid" style="gap:1rem">
  <?php foreach ($messages as $m) { ?>
    <article class="card reveal" style="padding:1.2rem">
      <div class="page-head" style="margin-bottom:.5rem"><strong><?= e($m['nom']) ?></strong> <span class="muted"><?= e($m['email']) ?></span>
        <span><?php if (!$m['lu']) { ?><span class="pill warn">Nouveau</span><?php } ?> <span class="muted"><?= e($m['cree_le']) ?></span></span></div>
      <?php if ($m['sujet']) { ?><h3><?= e($m['sujet']) ?></h3><?php } ?>
      <p style="white-space:pre-wrap"><?= e($m['message']) ?></p>
      <div class="actions">
        <?php if (!$m['lu']) { ?><form method="post" style="display:inline"><?= csrf_field() ?><input type="hidden" name="id" value="<?= (int)$m['id'] ?>"><button class="btn btn-ghost btn-sm" type="submit">Marquer comme lu</button></form><?php } ?>
        <a class="btn btn-ghost btn-sm" href="mailto:<?= e($m['email']) ?>">Répondre</a>
        <form method="post" style="display:inline" data-confirm="Supprimer ce message ?"><?= csrf_field() ?><input type="hidden" name="action" value="delete"><input type="hidden" name="id" value="<?= (int)$m['id'] ?>"><button class="btn btn-danger btn-sm" type="submit">Supprimer</button></form>
      </div>
    </article>
  <?php } ?>
  </div>
</div></section>
<?php require __DIR__ . '/../includes/footer.php'; ?>
"""

ADMIN_USERS_PHP = r"""<?php
require __DIR__ . '/../includes/bootstrap.php';
$moi = require_admin();
$titre = 'Utilisateurs';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $id = (int)($_POST['id'] ?? 0);
    if ($id === (int)$moi['id']) {
        flash('Tu ne peux pas modifier ton propre compte ici.', 'error');
    } elseif (($_POST['action'] ?? '') === 'delete') {
        db()->prepare('DELETE FROM users WHERE id = ?')->execute([$id]);
        flash('Utilisateur supprimé.');
    } else {
        $role = ($_POST['role'] ?? '') === 'admin' ? 'admin' : 'user';
        db()->prepare('UPDATE users SET role = ? WHERE id = ?')->execute([$role, $id]);
        flash('Rôle modifié.');
    }
    redirect_self();
}
$utilisateurs = db()->query('SELECT id, nom, email, role, cree_le FROM users ORDER BY id')->fetchAll();
require __DIR__ . '/../includes/header.php';
?>
<section class="section"><div class="container">
  <?php admin_nav(); ?>
  <div class="page-head"><h1 style="font-size:1.8rem;margin:0">Utilisateurs</h1><span class="pill"><?= count($utilisateurs) ?></span></div>
  <div class="table-wrap"><table>
    <thead><tr><th>#</th><th>Nom</th><th>Email</th><th>Rôle</th><th>Inscrit le</th><th></th></tr></thead>
    <tbody>
    <?php foreach ($utilisateurs as $u) { ?>
      <tr><td><?= (int)$u['id'] ?></td><td><?= e($u['nom']) ?></td><td><?= e($u['email']) ?></td>
        <td><span class="pill<?= $u['role'] === 'admin' ? '' : ' warn' ?>"><?= $u['role'] === 'admin' ? 'Admin' : 'Membre' ?></span></td><td><?= e($u['cree_le']) ?></td>
        <td class="actions"><?php if ((int)$u['id'] !== (int)$moi['id']) { ?>
          <form method="post"><?= csrf_field() ?><input type="hidden" name="id" value="<?= (int)$u['id'] ?>"><input type="hidden" name="role" value="<?= $u['role'] === 'admin' ? 'user' : 'admin' ?>"><button class="btn btn-ghost btn-sm" type="submit"><?= $u['role'] === 'admin' ? 'Retirer admin' : 'Passer admin' ?></button></form>
          <form method="post" data-confirm="Supprimer cet utilisateur ?"><?= csrf_field() ?><input type="hidden" name="action" value="delete"><input type="hidden" name="id" value="<?= (int)$u['id'] ?>"><button class="btn btn-danger btn-sm" type="submit">Supprimer</button></form>
        <?php } ?></td></tr>
    <?php } ?>
    </tbody>
  </table></div>
</div></section>
<?php require __DIR__ . '/../includes/footer.php'; ?>
"""

NOT_FOUND_PHP = r"""<?php
require __DIR__ . '/includes/bootstrap.php';
http_response_code(404);
$titre = 'Page introuvable';
require __DIR__ . '/includes/header.php';
?>
<section class="section"><div class="container empty">
  <h1>404</h1><p>Cette page n'existe pas (ou plus).</p>
  <a class="btn btn-primary" href="<?= e(url('index.php')) ?>">Retour à l'accueil</a>
</div></section>
<?php require __DIR__ . '/includes/footer.php'; ?>
"""

HTACCESS_RACINE = r"""# Sécurité de base (Apache). Ignoré sans danger par le serveur PHP de test.
Options -Indexes
<IfModule mod_headers.c>
  Header always set X-Content-Type-Options "nosniff"
  Header always set X-Frame-Options "SAMEORIGIN"
  Header always set Referrer-Policy "strict-origin-when-cross-origin"
</IfModule>
# Fichiers qui ne doivent jamais être téléchargés
<FilesMatch "\.(sqlite|sql|md|json|log|ini|example)$">
  Require all denied
</FilesMatch>
ErrorDocument 404 /404.php
# Quand le site est en ligne avec HTTPS, retire les # des 3 lignes suivantes pour forcer le cadenas :
# RewriteEngine On
# RewriteCond %{HTTPS} off
# RewriteRule ^(.*)$ https://%{HTTP_HOST}%{REQUEST_URI} [L,R=301]
"""

HTACCESS_INTERDIT = "# Ce dossier n'est pas accessible depuis le navigateur.\nRequire all denied\n"

ROBOTS = "User-agent: *\nDisallow: /admin/\nDisallow: /includes/\nDisallow: /data/\nDisallow: /database/\n"
