export type IntegrationMode =
  | "MODE_1_NATIVE"
  | "MODE_2_TV_WEB"
  | "MODE_3_COMPATIBILITY";

export interface UniversalAppManifest {
  id: string;
  name: string;
  categoryKicker: string;
  typeLabel: string;
  description: string;
  icon: string;
  ambientFrom: string;
  ambientTo: string;
  url?: string;
  launchCommand: string;
  integrationMode: IntegrationMode;
}

export const INITIAL_APPS: UniversalAppManifest[] = [
  {
    id: "youtube",
    name: "YouTube",
    categoryKicker: "VIDEO",
    typeLabel: "TV web app",
    description: "Watch live streams, music videos and the latest from your favorite creators.",
    icon: "/icons-youtube.svg",
    ambientFrom: "rgba(248, 113, 113, 0.15)",
    ambientTo: "rgba(254, 226, 200, 0.26)",
    url: "https://www.youtube.com/tv",
    launchCommand: "/usr/local/bin/herbos-launch-app youtube",
    integrationMode: "MODE_2_TV_WEB"
  },
  {
    id: "netflix",
    name: "Netflix",
    categoryKicker: "MOVIES & TV",
    typeLabel: "Web app",
    description: "Watch Netflix movies, series, documentaries, and originals on your TV.",
    icon: "/icons-netflix.svg",
    ambientFrom: "rgba(239, 68, 68, 0.14)",
    ambientTo: "rgba(244, 180, 140, 0.22)",
    url: "https://www.netflix.com/browse",
    launchCommand: "/usr/local/bin/herbos-launch-app netflix",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "primevideo",
    name: "Prime Video",
    categoryKicker: "MOVIES & TV",
    typeLabel: "Web app",
    description: "Stream Amazon Originals, movies, live sports, and channels.",
    icon: "/icons-primevideo.svg",
    ambientFrom: "rgba(14, 165, 233, 0.16)",
    ambientTo: "rgba(191, 219, 254, 0.28)",
    url: "https://www.primevideo.com",
    launchCommand: "/usr/local/bin/herbos-launch-app primevideo",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "espn",
    name: "ESPN",
    categoryKicker: "SPORTS",
    typeLabel: "Web app",
    description: "Watch live sports, studio shows, and ESPN originals.",
    icon: "/icons-espn.svg",
    ambientFrom: "rgba(220, 38, 38, 0.16)",
    ambientTo: "rgba(254, 202, 202, 0.24)",
    url: "https://www.espn.com/watch/",
    launchCommand: "/usr/local/bin/herbos-launch-app espn",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "disneyplus",
    name: "Disney+",
    categoryKicker: "MOVIES & TV",
    typeLabel: "Web app",
    description: "Stream Disney, Pixar, Marvel, Star Wars, and National Geographic.",
    icon: "/icons-disneyplus.svg",
    ambientFrom: "rgba(37, 99, 235, 0.16)",
    ambientTo: "rgba(191, 219, 254, 0.28)",
    url: "https://www.disneyplus.com/",
    launchCommand: "/usr/local/bin/herbos-launch-app disneyplus",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "hbomax",
    name: "HBO Max",
    categoryKicker: "MOVIES & TV",
    typeLabel: "Web app",
    description: "Watch HBO series, Max originals, movies, and live events.",
    icon: "/icons-hbomax.svg",
    ambientFrom: "rgba(88, 28, 135, 0.18)",
    ambientTo: "rgba(196, 181, 253, 0.26)",
    url: "https://www.max.com/",
    launchCommand: "/usr/local/bin/herbos-launch-app hbomax",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "hulu",
    name: "Hulu",
    categoryKicker: "MOVIES & TV",
    typeLabel: "Web app",
    description: "Stream current TV, Hulu Originals, movies, and live TV.",
    icon: "/icons-hulu.svg",
    ambientFrom: "rgba(34, 197, 94, 0.16)",
    ambientTo: "rgba(187, 247, 208, 0.26)",
    url: "https://www.hulu.com/",
    launchCommand: "/usr/local/bin/herbos-launch-app hulu",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "peacock",
    name: "Peacock",
    categoryKicker: "MOVIES & TV",
    typeLabel: "Web app",
    description: "Watch NBC hits, Peacock originals, movies, and live sports.",
    icon: "/icons-peacock.svg",
    ambientFrom: "rgba(15, 23, 42, 0.18)",
    ambientTo: "rgba(251, 191, 36, 0.22)",
    url: "https://www.peacocktv.com/",
    launchCommand: "/usr/local/bin/herbos-launch-app peacock",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "jiohotstar",
    name: "JioHotstar",
    categoryKicker: "MOVIES & TV",
    typeLabel: "Web app",
    description: "Disney, Pixar, Marvel, Star Wars, National Geographic, and live sports.",
    icon: "/icons-jiohotstar.svg",
    ambientFrom: "rgba(20, 145, 155, 0.17)",
    ambientTo: "rgba(234, 211, 168, 0.30)",
    url: "https://www.hotstar.com/in",
    launchCommand: "/usr/local/bin/herbos-launch-app jiohotstar",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "spotify",
    name: "Spotify",
    categoryKicker: "MUSIC",
    typeLabel: "Web app",
    description: "Stream music, albums, playlists, and podcasts over HDMI audio.",
    icon: "/icons-spotify.svg",
    ambientFrom: "rgba(34, 197, 94, 0.15)",
    ambientTo: "rgba(209, 250, 229, 0.26)",
    url: "https://open.spotify.com",
    launchCommand: "/usr/local/bin/herbos-launch-app spotify",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "sonyliv",
    name: "SonyLIV",
    categoryKicker: "SPORTS & SERIES",
    typeLabel: "Web app",
    description: "Follow live matches, Sony originals and your favorite TV shows.",
    icon: "/icons-sonyliv.svg",
    ambientFrom: "rgba(136,99,224,.25)",
    ambientTo: "rgba(240,171,68,.18)",
    url: "https://www.sonyliv.com/",
    launchCommand: "/usr/local/bin/herbos-launch-app sonyliv",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "kodi",
    name: "Kodi",
    categoryKicker: "MEDIA CENTRE",
    typeLabel: "Native app",
    description: "Play local movies, external USB drives, and SMB or NFS network shares.",
    icon: "/icons-kodi.svg",
    ambientFrom: "rgba(6, 182, 212, 0.16)",
    ambientTo: "rgba(207, 250, 254, 0.28)",
    launchCommand: "/usr/local/bin/herbos-launch-app kodi",
    integrationMode: "MODE_1_NATIVE"
  },
  {
    id: "plex",
    name: "Plex",
    categoryKicker: "MEDIA CENTRE",
    typeLabel: "TV web app",
    description: "Stream your personal media library and free live channels.",
    icon: "/icons-plex.svg",
    ambientFrom: "rgba(245, 158, 11, 0.16)",
    ambientTo: "rgba(254, 243, 199, 0.30)",
    url: "https://app.plex.tv/desktop",
    launchCommand: "/usr/local/bin/herbos-launch-app plex",
    integrationMode: "MODE_2_TV_WEB"
  },
  {
    id: "jellyfin",
    name: "Jellyfin",
    categoryKicker: "MEDIA CENTRE",
    typeLabel: "Native app",
    description: "Browse your server and play movies with Jellyfin Media Player.",
    icon: "/icons-jellyfin.svg",
    ambientFrom: "rgba(168, 85, 247, 0.16)",
    ambientTo: "rgba(233, 213, 255, 0.28)",
    launchCommand: "/usr/local/bin/herbos-launch-app jellyfin",
    integrationMode: "MODE_1_NATIVE"
  },
  {
    id: "browser",
    name: "Browser",
    categoryKicker: "WEB",
    typeLabel: "Web app",
    description: "Search Google, open tabs and browse the web in Brave with your remote.",
    icon: "/icons-browser.svg",
    ambientFrom: "rgba(59, 130, 246, 0.15)",
    ambientTo: "rgba(219, 234, 254, 0.28)",
    url: "https://www.google.com/",
    launchCommand: "/usr/local/bin/herbos-launch-app browser",
    integrationMode: "MODE_3_COMPATIBILITY"
  },
  {
    id: "mirror",
    name: "Screen Mirroring",
    categoryKicker: "AIRPLAY",
    typeLabel: "Native app",
    description: "Share your Mac, iPhone or iPad screen and audio on this TV. Choose Screen Mirroring in Control Center.",
    icon: "/icons-mirror.svg",
    ambientFrom: "rgba(54, 154, 223, 0.18)",
    ambientTo: "rgba(184, 222, 250, 0.32)",
    launchCommand: "/usr/local/bin/herbos-launch-app mirror",
    integrationMode: "MODE_1_NATIVE"
  }
];
