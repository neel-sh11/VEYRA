export type Visibility = "private" | "public" | "unlisted";
export type ThemeMode = "light" | "dark" | "system";
export type AccentTone = "terracotta" | "amber";
export type ChatDensity = "comfortable" | "compact";

export interface User {
  id: number;
  email: string;
  display_name: string;
  created_at: string;
}

export interface Character {
  id: number;
  owner_id: number | null;
  slug: string | null;
  name: string;
  avatar_url: string | null;
  short_description: string;
  long_description: string;
  personality: string;
  background: string;
  speaking_style: string;
  greeting: string;
  example_dialogue?: string;
  system_instructions?: string;
  category: string | null;
  tags: string;
  visibility: Visibility;
  conversation_count: number;
  is_favorited: boolean;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: number;
  role: "user" | "assistant";
  content: string;
  model: string | null;
  status: string;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  created_at: string;
}

export interface Conversation {
  id: number;
  character_id: number;
  character_name?: string | null;
  character_avatar_url?: string | null;
  title: string;
  summary?: string | null;
  has_more_messages?: boolean;
  created_at: string;
  updated_at: string;
  last_message_at: string | null;
  is_archived: boolean;
  messages?: Message[];
}

export interface MessagePage {
  messages: Message[];
  has_more: boolean;
  next_before_id: number | null;
}

export interface CharacterInput {
  name: string;
  avatar_url: string | null;
  short_description: string;
  long_description: string;
  personality: string;
  background: string;
  speaking_style: string;
  greeting: string;
  example_dialogue: string;
  system_instructions: string;
  category: string | null;
  tags: string;
  visibility: Visibility;
}

export interface ChatPreferences {
  density: ChatDensity;
  showTimestamps: boolean;
  enterToSend: boolean;
}
