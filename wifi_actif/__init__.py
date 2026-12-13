"""
Compétence Wi-Fi active de Crix : scan, capture de handshake, cassage, deauth, flood,
jumeau (evil twin), audit complet.

Deux modules publics, exactement comme securite.py :
    analyser(original, n)     -> intention, ou None
    executer(intention, ctx)  -> (réponse, fait), ou None

L'audit DÉFENSIF existant (audit_wifi.py, netsh) reste en place et n'est pas modifié :
cette compétence le complète quand la machine sait faire de la radio active, et le
moteur d'analyse de wifi_actif/analyse.py sait aussi lire les résultats de netsh.
"""

from . import execution, intentions

analyser = intentions.analyser
executer = execution.executer

GENRES = intentions.GENRES