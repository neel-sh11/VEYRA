import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Persona — AI Character Conversations",
    short_name: "Persona",
    description: "Chat with thoughtful AI characters with persistent memory.",
    start_url: "/",
    display: "standalone",
    background_color: "#faf8f5",
    theme_color: "#c26d4a",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
