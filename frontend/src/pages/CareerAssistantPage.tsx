import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Bot, Send } from "lucide-react";
import { api } from "../api/client";

interface ChatMsg {
  role: "user" | "assistant";
  text: string;
  references?: { label: string; to: string }[];
}

const PROMPTS = [
  "Compare my best five opportunities.",
  "Why was this company flagged?",
  "Which skills should I learn next?",
  "Show companies I already contacted.",
  "Which applications have received replies?",
];

export const CareerAssistantPage: React.FC = () => {
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: "assistant",
      text: "Ask me anything about your real discovered jobs, ScamShield flags, missing skills, contacted companies, or replies. I never invent data or send emails automatically.",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  const send = async (text: string) => {
    const clean = text.trim();
    if (!clean || busy) return;
    setMessages((prev) => [...prev, { role: "user", text: clean }]);
    setInput("");
    setBusy(true);
    try {
      const res = await api.assistantChat(clean);
      setMessages((prev) => [...prev, { role: "assistant", text: res.reply, references: res.references }]);
    } catch (e: unknown) {
      setMessages((prev) => [...prev, { role: "assistant", text: `Error: ${(e as Error).message}` }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4 max-w-4xl">
      <div>
        <h1 className="font-display text-[20px] font-semibold tracking-tight">AI Career Command Center</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          Grounded assistant querying your actual database records with clickable citations. Never triggers email sending.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {PROMPTS.map((p) => (
          <button key={p} onClick={() => send(p)} className="rounded-full border border-[#EDE4E7] dark:border-[#322A2E] bg-white dark:bg-[#1E1A1D] px-3 py-1 text-xs hover:border-[#B84468] transition-colors">
            {p}
          </button>
        ))}
      </div>

      <div className="card p-4 space-y-4 min-h-[420px] flex flex-col">
        <div className="flex-1 space-y-3 overflow-y-auto max-h-[52vh] pr-1">
          {messages.map((m, i) => (
            <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className={`max-w-[85%] rounded-[14px] px-4 py-3 text-sm whitespace-pre-wrap ${m.role === "user" ? "bg-[#B84468] text-white" : "bg-[#FFF5F7] dark:bg-[#2B1E23] text-[#17231F] dark:text-[#F8FAFC] border border-[#EDE4E7] dark:border-[#322A2E]"}`}>
                {m.role === "assistant" && (
                  <p className="text-[11px] font-semibold text-[#B84468] dark:text-[#E28AA5] mb-1 inline-flex items-center gap-1">
                    <Bot className="w-3.5 h-3.5" /> CareerPilot Assistant
                  </p>
                )}
                <p>{m.text}</p>
                {m.references && m.references.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 mt-2.5 pt-2 border-t border-[#EDE4E7] dark:border-[#322A2E]">
                    {m.references.map((ref) => (
                      <Link key={`${ref.to}-${ref.label}`} to={ref.to} className="rounded-full bg-white dark:bg-[#1A1619] border border-[#EDE4E7] dark:border-[#322A2E] px-2.5 py-0.5 text-[11px] font-medium text-[#B84468] dark:text-[#E28AA5] hover:underline">
                        {ref.label} →
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>

        <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="flex gap-2 pt-3 border-t border-[#EDE4E7] dark:border-[#322A2E]">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about your opportunities, ScamShield flags, skills, or replies..."
            className="input-field"
          />
          <button type="submit" disabled={busy || !input.trim()} className="btn-primary text-xs px-4">
            <Send className="w-4 h-4" /> Ask
          </button>
        </form>
      </div>
    </div>
  );
};
