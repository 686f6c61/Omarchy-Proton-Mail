# Omarchy Proton Mail

[English](README.md) | [Español](README.es.md) | **Français** | [Deutsch](README.de.md) | [Italiano](README.it.md) | [中文](README.zh.md)

Un plugin pour le shell d'[Omarchy](https://omarchy.org) qui affiche dans la
barre le **nombre de messages Proton Mail non lus**, envoie une
**notification de bureau** à l'arrivée d'un nouveau message et, si vous
l'activez, liste vos **messages les plus récents** dans un panneau.

Sans extension de navigateur ni Proton Mail Bridge. Fonctionne avec les
comptes Proton gratuits et payants. Testé sur Omarchy 4.6.

![Panneau avec les messages récents](preview.png)

![Notification de nouveau message](docs/notification.png)

## Installation

```bash
omarchy plugin add https://github.com/686f6c61/Omarchy-Proton-Mail --enable
```

C'est tout : le plugin tient entièrement dans son dossier
(`~/.config/omarchy/plugins/io.github.686f6c61.proton-mail/`), rien n'est
copié ailleurs et aucune autre configuration n'est modifiée. Aucun droit
d'administrateur n'est nécessaire.

Cliquez sur le widget et choisissez **Ouvrir Proton Mail**. Il s'ouvre comme
une fenêtre d'application web avec son propre profil de navigateur : vous vous
connectez une seule fois, séparément de votre navigateur principal.

### Dépendances

Tout, sauf le navigateur, est fourni avec Omarchy :

- Un navigateur basé sur Chromium (Brave, Chrome, Chromium, Edge, Vivaldi,
  Opera ou Helium) pour ouvrir l'application web. Votre navigateur par défaut
  est utilisé s'il en fait partie.
- `python3` (bibliothèque standard uniquement), `jq` et `hyprctl`.

### Facultatif : une entrée dans le lanceur d'applications

Le widget suffit pour ouvrir Proton Mail. Si vous le voulez aussi dans le
lanceur (SUPER + ESPACE), créez l'entrée vous-même :

```bash
P=~/.config/omarchy/plugins/io.github.686f6c61.proton-mail
omarchy webapp install "Proton Mail" https://mail.proton.me \
  "$P/assets/proton-mail.png" "$P/bin/omarchy-protonmail-focus-or-launch"
```

Ajoutez ` --messages` à l'intérieur du dernier argument entre guillemets si
vous utilisez la liste des messages (voir plus bas).

## Utilisation

- **Clic gauche ou droit** : ouvre le panneau. Il affiche l'état, une ligne
  qui ouvre ou met au premier plan Proton Mail, et les deux interrupteurs.
- **Clic du milieu** : ouvre ou met au premier plan Proton Mail directement.
  Une fenêtre existante est réutilisée, jamais dupliquée.
- **Clavier**, panneau ouvert : Haut/Bas pour se déplacer, Entrée pour
  activer, Échap pour fermer.
- Cliquer sur une notification met aussi Proton Mail au premier plan.

![États du widget : fermé, ouvert, non lus, plus de 99](docs/states.png)

| Widget               | Signification                    |
|----------------------|----------------------------------|
| 󰇯 atténué            | Proton Mail n'est pas ouvert     |
| 󰇯 normal             | Ouvert, rien de non lu           |
| 󰇮 N (en évidence)    | N messages non lus               |
| 󰇮 99+ (en évidence)  | Plus de 99 non lus               |

Sur une barre verticale, le widget n'affiche que l'icône ; la mise en évidence
et l'infobulle donnent le nombre.

Le widget suit en direct la langue d'Omarchy (Setup > Region > Language). Il
fournit English, Español, Français, Deutsch, Italiano et 简体中文 ; les autres
langues retombent sur l'anglais. Les traductions sont de simples fichiers JSON
dans `i18n/`, et les nouvelles sont les bienvenues.

## Fonctionnement

**Compteur de non lus.** Proton Mail le place dans le titre de la page —
`(3) Inbox | vous@example.org | Proton Mail` — et le compositeur transmet déjà
les titres des fenêtres au shell. Le widget les lit là : pas d'interrogation
périodique, pas de minuteur, pas de processus auxiliaire tant qu'il reste dans
la barre. Toute fenêtre compte : l'application web, un onglet ordinaire du
navigateur affichant Proton Mail, ou l'application de bureau de Proton si son
titre porte le compteur.

**Notifications.** Quand le compteur augmente, une notification est envoyée.
Ouvrir Proton Mail avec du courrier déjà en attente n'est pas annoncé.

**Messages récents (facultatif, désactivé par défaut).** Activez *Afficher les
messages récents* dans le panneau, fermez Proton Mail puis rouvrez-le depuis
le widget. Dans ce mode, l'application web est lancée par
`bin/omarchy-protonmail-broker` avec `--remote-debugging-pipe` : le navigateur
parle le protocole DevTools sur deux tubes hérités du broker, donc **il n'y a
aucun port de débogage**, fixe ou aléatoire, auquel quoi que ce soit d'autre
puisse se connecter. Le broker :

- répond à une seule requête en lecture seule sur un socket unix de votre
  répertoire d'exécution (`$XDG_RUNTIME_DIR/omarchy-protonmail/broker.sock`,
  mode 0600 dans un répertoire 0700, pair vérifié par `SO_PEERCRED`) :
  expéditeur, objet, heure et indicateur non lu des dernières lignes,
  tronqués. Pas de corps de message, pas de cookies, aucun moyen d'exécuter
  quoi que ce soit dans la page ;
- reçoit cette requête de `bin/omarchy-protonmail-recent`, que le widget
  n'exécute qu'à l'ouverture du panneau ou quand le compteur change ;
- transmet à votre navigateur par défaut les liens sur lesquels vous cliquez
  dans un message, pour qu'ils s'ouvrent dans votre profil principal. Il ne
  le fait que lorsque le navigateur lui-même signale qu'un clic a ouvert le
  lien, une fois par onglet et au plus cinq fois en dix secondes. Les onglets
  ouverts par autre chose (un script, une extension) restent où ils sont, et
  les fenêtres qui naviguent ne sont jamais touchées, donc la connexion via
  un fournisseur d'identité fonctionne.

Tout processus exécuté sous votre utilisateur se trouve à l'intérieur de cette
frontière — c'est ainsi que fonctionne un bureau Linux —, et c'est pourquoi
cette fonction est à activer et non le réglage par défaut. Interrupteur
éteint, rien de tout cela ne s'exécute : Proton Mail est une simple fenêtre
d'application web et le plugin ne lit que son titre.

Le contenu d'un message est écrit par son expéditeur. Sa longueur est limitée
à trois niveaux (broker, client, widget) et il n'est jamais affiché autrement
qu'en texte brut.

## Réglages

Les deux interrupteurs du panneau sont enregistrés au clic. Tout peut aussi se
régler depuis le terminal, en direct :

```bash
omarchy bar set io.github.686f6c61.proton-mail notify false
omarchy bar set io.github.686f6c61.proton-mail showMessages true
omarchy bar set io.github.686f6c61.proton-mail recentCount 7
omarchy bar set io.github.686f6c61.proton-mail nickname "Mon courrier"
```

- `notify` (par défaut `true`) : notification quand le compteur augmente.
- `showMessages` (par défaut `false`) : liste des messages récents, décrite
  ci-dessus.
- `recentCount` (1–20, par défaut 5) : nombre de messages à lister.
- `nickname` (vide par défaut) : texte de l'en-tête du panneau quand rien
  n'est non lu, à la place de « Boîte à jour ».

## Dépannage

- **Le panneau demande de fermer Proton Mail et de l'ouvrir d'ici** : la
  fenêtre ouverte n'a pas été lancée en mode liste. Fermez-la et utilisez le
  widget.
- **Le panneau demande de se connecter** : connectez-vous dans la fenêtre
  Proton Mail ; son profil a sa propre session.
- **Le compteur reste à zéro** : il est lu dans le `(N)` au début du titre de
  la fenêtre. Vérifiez avec `hyprctl clients -j | jq '.[].title'`.
- **La liste est vide alors que vous êtes connecté** : Proton a modifié sa
  page. Ouvrez un ticket ; les sélecteurs sont dans
  `bin/omarchy-protonmail-broker`.
- **Le panneau semble inchangé après `omarchy plugin update`** : le shell peut
  garder chargée la version précédente d'un plugin. Lancez
  `omarchy restart shell`.
- **Rien ne s'ouvre** : aucun navigateur basé sur Chromium n'a été trouvé.
  Installez-en un avec `omarchy install browser chromium`.

## Mise à niveau depuis 1.x

La version 2 a un nouvel identifiant de plugin et n'utilise plus `install.sh`.
Retirez d'abord l'ancienne copie ; votre session Proton Mail est conservée.

```bash
omarchy plugin remove 686f6c61.proton-mail --yes
rm -f ~/.local/share/omarchy-protonmail/omarchy-protonmail-* ~/.local/share/omarchy-protonmail/proton-mail.*
omarchy webapp remove "Proton Mail"
```

Installez ensuite comme indiqué plus haut. Les réglages `language` et
`intervalSec` disparaissent : le widget suit la langue d'Omarchy et
n'interroge plus rien périodiquement.

## Suppression

```bash
omarchy plugin remove io.github.686f6c61.proton-mail --yes
```

Pour supprimer aussi le profil de navigateur de Proton Mail (votre session) et
l'entrée facultative du lanceur :

```bash
rm -rf ~/.local/share/omarchy-protonmail
omarchy webapp remove "Proton Mail"
```

## Développement

```bash
node --test tests/*.test.mjs
python3 -m unittest discover -s tests
omarchy plugin validate .
omarchy agent look plugin . --set unread=3 --set mailOpen=true
```

## Licence

[MIT](LICENSE) © 686f6c61 <github@00b.tech>. Proton Mail est une marque de
Proton AG ; ce projet n'est ni affilié à Proton ni approuvé par Proton.
