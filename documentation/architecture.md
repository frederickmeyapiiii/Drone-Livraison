# Architecture du projet — Drone de livraison

## 1. Objectif

Développer la partie logicielle d'un drone capable d'effectuer une livraison.

Le logiciel devra permettre de communiquer avec le drone, récupérer ses informations et suivre son état.

## 2. Architecture générale

Utilisateur
↓
Interface web
↓
API / Serveur
↓
Raspberry Pi
↓
Électronique du drone

## 3. Interface web

L'interface permettra notamment de consulter :

- l'état du drone
- le niveau de batterie
- sa position
- sa destination
- l'état de la livraison

## 4. API / Serveur

L'API servira d'intermédiaire entre l'interface web et le Raspberry Pi.

Elle permettra notamment de :

- recevoir les informations du drone
- transmettre les informations à l'interface
- recevoir des commandes de l'interface
- transmettre les commandes au Raspberry Pi

## 5. Raspberry Pi

Le Raspberry Pi constituera l'ordinateur embarqué du système.

Il devra :

- communiquer avec les composants électroniques
- récupérer les données des capteurs
- transmettre les données au serveur
- recevoir des commandes

## 6. Électronique

La partie électronique comprendra notamment les capteurs et autres composants nécessaires au fonctionnement du drone.

Cette partie sera développée par les membres de l'équipe responsables de l'électronique.

# LE SCHEMA MENTAL

## L'interface web (index.html, script.js, style.css) :
 C'est l'écran de contrôle. Elle permet de commander / lancer une mission, d'afficher la carte et la télémétrie, d'afficher le QR code, et de montrer l'état de la livraison (scan validé, pince ouverte, colis déposé).   
 ## Le serveur Python Flask (drone.py sur la Raspberry Pi) : 
 C'est le chef d'orchestre. Il héberge le site (via static_folder='site') et expose des routes API (/api/...) que le navigateur appelle régulièrement pour envoyer des ordres ou récupérer l'état du drone.   
 ## La télémétrie & le GPS (Pixhawk + pymavlink + GPS du drone) : 
 Le GPS capte la position du drone, le contrôleur de vol (Pixhawk) centralise position, altitude, batterie et état de vol, et envoie ces messages MAVLink vers la Raspberry Pi (ex. via /dev/ttyACM0). drone.py lit ces données et les renvoie au site web.   
 ## Le mécanisme de livraison (QR code + scan + pince) :
 À la commande (ex. commande de crêpes), le backend génère un QR code unique lié à cette commande.
 Quand le drone arrive / le client scanne le QR code (ou qu'un capteur/caméra/bouton valide le scan), le backend enregistre scan_effectue = True.
 Une fois le scan validé, la Raspberry Pi commande l'ouverture de la pince (ex. via une broche GPIO / servo-moteur ou commande aux/servo via le Pixhawk) pour déposer le colis, puis met à jour l'état du site (Colis déposé / étape de livraison validée).