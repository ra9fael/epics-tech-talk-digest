export type Lang = "en" | "zh" | "ja" | "ko" | "fr" | "de" | "ru";

export type LangDict = Partial<Record<Lang, string>>;

export interface Message {
  id: string;
  title: string;
  author: string;
  date: string;
  link: string;
  category?: string;
  tags?: string[];
  summary_no_ai?: string;
  new_content?: string;
}

export interface AiSummary {
  title?: LangDict;
  summary?: LangDict;
  message_summaries?: Record<string, LangDict>;
  summary_mt_languages?: string[];
  category?: string;
  status?: string;
  tags?: string[];
  outcome?: LangDict | string;
  model?: string;
}

export interface Thread {
  thread: string;
  messages: Message[];
  ai?: AiSummary;
  ai_status?: string;
}

export interface Digest {
  date: string;
  generated_at?: string;
  message_count?: number;
  thread_count?: number;
  threads: Thread[];
}
