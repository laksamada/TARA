export type PageError = { message: string; stack: string | null; at: string };
export type FailedRequest = { method: string; path: string; status: number; at: string };
/** What the loader knows about the page. The frame adds the browser name. */
export type PageSignals = {
  page: string; title: string | null; viewport: string; locale: string; release: string | null;
  errors: PageError[]; requests: FailedRequest[];
};
export type Signals = PageSignals & { browser: string };

export type Question = { key: string; text: string; options: { value: string; label: string }[] };
export type Ticket = {
  id: string; site: string; message: string; masked: string[]; status: string; label: string; answer: string;
  contact_name: string; question: Question | null; can_confirm: boolean;
  replies: { from: "you" | "team"; body: string; at: string }[];
  test: boolean; created_at: string; updated_at: string;
};
