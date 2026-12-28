"use client";

import { useState, useRef, useEffect, useMemo, useSyncExternalStore } from "react";
import {
  ArrowDownToLine, ArrowRight, ArrowUp, BookOpen, FileText, Files, Layers,
  History, LoaderCircle, MessageSquare, Paperclip, Plus, Scale, Search, TextQuote, Trash2, X,
} from "lucide-react";
import axios from "axios";
import ChatMarkdown from "./chat-markdown";
import {
  activateConversation, activeSnapshot, addMessages, emptyActive, emptyHistory,
  historySnapshot, parseHistory, removeConversation, subscribeHistory,
  type Message,
} from "./conversation-history";

const apiBaseUrl = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");

const documentTitles = {
  "MUTUAL NON-DISCLOSURE AGREEMENT": "mutual_nda",
  "NON-DISCLOSURE AGREEMENT (NDA)": "one_way_nda",
  "RENTAL AGREEMENT": "rental_agreement",
  "LEGAL DEMAND NOTICE": "legal_notice",
  "EMPLOYMENT AGREEMENT": "employment_agreement",
  "GENERAL AFFIDAVIT": "affidavit",
  "CONTRACT AGREEMENT": "contract",
  "LEGAL PETITION": "petition",
} as const;

function documentBody(text: string) {
  return text.trim().replace(/^Successfully generated [^\n]+:\s*/, "");
}

function documentTitle(text: string) {
  const heading = text.split("\n", 1)[0].trim();
  return Object.hasOwn(documentTitles, heading) ? heading as keyof typeof documentTitles : undefined;
}

const tools = [
  { label: "Search precedents", icon: Search, prompt: "Search precedents locally: " },
  { label: "Summarize judgment", icon: TextQuote, prompt: "Summarize locally: " },
  { label: "Classify a case", icon: Layers, prompt: "Classify locally: " },
];

const draftPrompts = {
  "Mutual NDA": "Draft a mutual NDA between ",
  "One-way NDA": "Draft a one-way NDA. Disclosing party: ",
  "Rental agreement": "Draft a rental agreement. Landlord: ",
  "Legal notice": "Draft a legal demand notice. Sender: ",
  "Employment agreement": "Draft an employment agreement. Employer: ",
  "Affidavit": "Draft an affidavit. Deponent: ",
  "Contract": "Draft a services contract between ",
  "Petition": "Draft a petition. Petitioner: ",
};

const actions = [
  { ...tools[0], description: "Find relevant cases and judgment PDFs.", prompt: "Search precedents locally: property disputes over inherited land" },
  { ...tools[1], description: "Condense a judgment excerpt with local T5." },
  { label: "Draft a document", icon: FileText, description: "Start a mutual NDA and export it as a PDF.", prompt: draftPrompts["Mutual NDA"] },
  { ...tools[2], description: "Predict whether a case is civil or criminal." },
];

export default function Home() {
  const savedHistory = useSyncExternalStore(subscribeHistory, historySnapshot, emptyHistory);
  const activeId = useSyncExternalStore(subscribeHistory, activeSnapshot, emptyActive);
  const history = useMemo(() => parseHistory(savedHistory), [savedHistory]);
  const activeConversation = history.find((item) => item.id === activeId);
  const messages = activeConversation?.messages ?? [];
  const [historyWarning, setHistoryWarning] = useState(false);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [attachment, setAttachment] = useState<File | null>(null);
  const [attachmentError, setAttachmentError] = useState("");
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const conversationRef = useRef<HTMLDivElement>(null);
  const mobileHistoryRef = useRef<HTMLDetailsElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (activeConversation) messagesEndRef.current?.scrollIntoView({ block: "nearest" });
    else conversationRef.current?.scrollTo({ top: 0 });
  }, [activeConversation, isLoading]);

  const selectPrompt = (prompt: string) => {
    setInput(prompt);
    inputRef.current?.focus();
  };

  const openConversation = (id: string) => {
    activateConversation(id);
    setInput("");
    setAttachment(null);
    setAttachmentError("");
    if (mobileHistoryRef.current) mobileHistoryRef.current.open = false;
  };

  const newConversation = () => openConversation("");

  const saveMessages = (id: string, additions: Message[]) => {
    setHistoryWarning(!addMessages(id, additions));
  };

  const deleteConversation = (id: string) => {
    if (!window.confirm("Delete this saved conversation from this browser?")) return;
    setHistoryWarning(!removeConversation(id));
    if (activeId === id) newConversation();
  };

  const sendMessage = async (messageText: string) => {
    if (!messageText.trim() || isLoading) return;

    const userMsg: Message = { id: crypto.randomUUID(), role: "user", content: messageText };
    const id = activeId || crypto.randomUUID();
    activateConversation(id);
    saveMessages(id, [userMsg]);
    setInput("");
    setIsLoading(true);

    try {
      const classification = userMsg.content.match(/^classify locally:\s*([\s\S]+)$/i);
      let response: string;
      if (classification) {
        const res = await axios.post<{ case_type: string }>(
          `${apiBaseUrl}/api/ml/classify`, { text: classification[1].trim() },
        );
        response = `Local classifier prediction: ${res.data.case_type}`;
      } else {
        const res = await axios.post<{ response: string }>(`${apiBaseUrl}/api/chat/`, {
          message: userMsg.content,
          session_id: id,
        });
        response = res.data.response;
      }

      const botMsg: Message = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: response,
      };

      saveMessages(id, [botMsg]);
    } catch (error) {
      const status = axios.isAxiosError(error) ? error.response?.status : undefined;
      const retryAfter = axios.isAxiosError(error) ? Number(error.response?.headers["retry-after"]) : NaN;
      let content = "Chat request failed. Please try again.";
      if (status === 429) {
        content = retryAfter > 0 && retryAfter <= 60
          ? `Chat is busy. Try again in ${retryAfter} seconds.`
          : "The chat usage limit has been reached. Try again later.";
      } else if (status === 503) {
        content = "Chat is temporarily unavailable. You can still use the local research tools.";
      } else if (status === 413) {
        content = "Chat messages may contain up to 24,000 characters.";
      }
      const errorMsg: Message = {
        id: crypto.randomUUID(),
        role: "assistant",
        content,
      };
      saveMessages(id, [errorMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  const chooseAttachment = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setAttachment(null);
    setAttachmentError("");
    if (!/\.(pdf|txt)$/i.test(file.name)) {
      setAttachmentError("Choose a PDF or UTF-8 text file.");
    } else if (file.size === 0 || file.size > 5 * 1024 * 1024) {
      setAttachmentError("Choose a nonempty file no larger than 5 MB.");
    } else {
      setAttachment(file);
    }
  };

  const summarizeFile = async () => {
    if (!attachment || isLoading) return;
    setIsLoading(true);
    setAttachmentError("");
    try {
      const contentType = /\.pdf$/i.test(attachment.name) ? "application/pdf" : "text/plain";
      type FileSummary = { summary: string; pages_read: number | null; total_pages: number | null };
      const result = attachment.size > 4_000_000
        ? await axios.post<FileSummary>(
            `${apiBaseUrl}/api/document/summarize-excerpt`,
            await (await import("./attachment-excerpt")).attachmentExcerpt(attachment),
          )
        : await axios.post<FileSummary>(
            `${apiBaseUrl}/api/document/summarize-attachment`, attachment,
            { headers: { "Content-Type": contentType } },
          );
      const { data } = result;
      const coverage = data.pages_read === null ? "" : ` Read from ${data.pages_read} of ${data.total_pages} PDF pages.`;
      const id = activeId || crypto.randomUUID();
      activateConversation(id);
      saveMessages(id, [
        { id: crypto.randomUUID(), role: "user", content: `Summarize file locally: ${attachment.name}` },
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: `**Local T5-small summary**\n\n${data.summary}\n\nT5 uses the first 512 input tokens.${coverage}`,
        },
      ]);
      setAttachment(null);
    } catch (error) {
      const detail = axios.isAxiosError(error) ? error.response?.data?.detail : undefined;
      setAttachmentError(typeof detail === "string" ? detail : "Could not summarize the attachment. Try again.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    sendMessage(input);
  };

  const handleDownloadPdf = async (text: string, msgId: string) => {
    try {
      setDownloadingId(msgId);
      const docText = documentBody(text);
      const title = documentTitle(docText);
      const response = await axios.post(
        `${apiBaseUrl}/api/document/export-pdf`,
        {
          text: title ? docText.slice(title.length).trimStart() : docText,
          title: title ?? "Legal Document",
        },
        { responseType: "blob" }
      );

      // Create download link
      const blob = new Blob([response.data], { type: "application/pdf" });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${title ? documentTitles[title] : "legal_document"}_${msgId}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error("PDF Download failed:", err);
      alert("Failed to export PDF. Please check server logs.");
    } finally {
      setDownloadingId(null);
    }
  };

  const historyList = (
    <div className="history-list">
      {history.length === 0 && <p>No conversations yet.</p>}
      {history.map((item) => {
        const title = item.messages.find((message) => message.role === "user")?.content.replace(/\s+/g, " ").trim() || "Conversation";
        return (
          <div key={item.id} className={`history-row${item.id === activeId ? " current" : ""}`}>
            <button
              className="history-open"
              type="button"
              title={title}
              aria-current={item.id === activeId ? "true" : undefined}
              onClick={() => openConversation(item.id)}
              disabled={isLoading}
            >
              <MessageSquare size={14} />
              <span>{title}</span>
            </button>
            <button
              className="history-delete"
              type="button"
              aria-label={`Delete conversation: ${title}`}
              title="Delete conversation"
              onClick={() => deleteConversation(item.id)}
              disabled={isLoading}
            ><Trash2 size={14} /></button>
          </div>
        );
      })}
      <p>{historyWarning ? "Browser storage unavailable or full. Recent changes may disappear on refresh." : "Saved in this browser."}</p>
    </div>
  );

  return (
    <main className="workspace">
      <aside className="sidebar" aria-label="Workspace tools">
        <button type="button" className="brand" onClick={newConversation} disabled={isLoading} aria-label="Nexus home">
          <span className="brand-mark"><Scale size={20} /></span>
          <span className="brand-name"><strong>Nexus</strong><span>Legal workspace</span></span>
        </button>

        <button className="new-chat" onClick={newConversation} disabled={isLoading}>
          <Plus size={17} /> New conversation
        </button>

        <nav className="tool-list" aria-label="Legal tools">
          <p className="tool-label">WORKSPACE</p>
          {tools.map(({ label, icon: Icon, prompt }) => (
            <button key={label} onClick={() => selectPrompt(prompt)} disabled={isLoading}>
              <Icon size={17} strokeWidth={1.7} /> {label}
            </button>
          ))}
          <details className="draft-list">
            <summary><Files size={17} strokeWidth={1.7} /> Document templates</summary>
            {Object.entries(draftPrompts).map(([name, prompt]) => (
              <button key={name} onClick={() => selectPrompt(prompt)} disabled={isLoading}>{name}</button>
            ))}
          </details>
          <section className="desktop-history" aria-label="Conversation history">
            <h2><History size={16} /> Conversation history</h2>
            {historyList}
          </section>
        </nav>

        <div className="sidebar-footer">
          <BookOpen size={17} strokeWidth={1.7} />
          <span><strong>Supreme Court of India</strong><small>3,551 indexed records · 2022–2025</small></span>
        </div>
      </aside>

      <section className="main-panel" aria-label="Legal assistant">
        <header className="topbar">
          <div className="topbar-title"><MessageSquare size={17} /> Legal assistant</div>
          <div className="mobile-tools">
          <select
            className="mobile-templates"
            aria-label="Document templates"
            value=""
            onChange={(event) => selectPrompt(event.target.value)}
            disabled={isLoading}
          >
            <option value="" disabled>Templates</option>
            {Object.entries(draftPrompts).map(([name, prompt]) => (
              <option key={name} value={prompt}>{name}</option>
            ))}
          </select>
          <details className="mobile-history" ref={mobileHistoryRef}>
            <summary><History size={15} /> History</summary>
            {historyList}
          </details>
          </div>
        </header>

        <div className="conversation" ref={conversationRef}>
          {messages.length === 0 ? (
            <div className="welcome">
              <div className="hero">
                <div className="hero-copy">
                  <p><Scale size={15} /> NEXUS LEGAL AI</p>
                  <h1>Legal research,<br />made clearer.</h1>
                  <span>Find Indian Supreme Court precedents, understand judgments, and draft legal documents.</span>
                </div>
              </div>

              <h2>What are you working on?</h2>
              <div className="action-grid">
                {actions.map(({ label, description, icon: Icon, prompt }) => (
                  <button className="action-card" key={label} onClick={() => selectPrompt(prompt)}>
                    <span className="action-icon"><Icon size={20} strokeWidth={1.65} /></span>
                    <strong>{label}</strong>
                    <span className="action-description">{description}</span>
                    <ArrowRight size={15} className="action-arrow" aria-hidden="true" />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="transcript" role="log" aria-label="Conversation" aria-live="polite">
              {messages.map((message) => {
                const body = documentBody(message.content);
                const title = message.role === "assistant" ? documentTitle(body) : undefined;
                return (
                  <article key={message.id} className={`message ${message.role}`}>
                    <div className="message-meta">
                      {message.role === "assistant" && <span className="assistant-mark"><Scale size={13} /></span>}
                      {message.role === "assistant" ? "Nexus" : "You"}
                    </div>
                    {title ? (
                      <div className="document">
                        <div className="document-bar">
                          <span><FileText size={17} /> {title}</span>
                          <button onClick={() => handleDownloadPdf(message.content, message.id)} disabled={downloadingId !== null}>
                            {downloadingId === message.id ? <LoaderCircle size={15} className="spin" /> : <ArrowDownToLine size={15} />}
                            {downloadingId === message.id ? "Exporting…" : "Download PDF"}
                          </button>
                        </div>
                        <div className="document-text">{body.slice(title.length).trimStart()}</div>
                      </div>
                    ) : (
                      <div className={message.role === "assistant" ? "message-text markdown-response" : "message-text"}>
                        {message.role === "assistant" ? <ChatMarkdown text={message.content} /> : message.content}
                      </div>
                    )}
                  </article>
                );
              })}
              {isLoading && <div className="working"><LoaderCircle size={16} className="spin" /> Working on your request…</div>}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        <footer className="composer-area">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.txt,application/pdf,text/plain"
            onChange={chooseAttachment}
            hidden
          />
          {attachment && (
            <div className="attachment" aria-label="Attached file">
              <FileText size={16} aria-hidden="true" />
              <div className="attachment-name">
                <strong title={attachment.name}>{attachment.name}</strong>
                <span>Processed locally with T5</span>
              </div>
              <button type="button" onClick={summarizeFile} disabled={isLoading}>Summarize file</button>
              <button type="button" className="remove-attachment" aria-label="Remove attachment" disabled={isLoading} onClick={() => {
                setAttachment(null);
                setAttachmentError("");
              }}><X size={16} /></button>
            </div>
          )}
          {attachmentError && <p className="attachment-error" role="alert">{attachmentError}</p>}
          <form className="composer" onSubmit={handleSubmit}>
            <button
              type="button"
              className="attach-button"
              aria-label="Attach a PDF or text file"
              title="Attach PDF or TXT (up to 5 MB)"
              disabled={isLoading}
              onClick={() => fileInputRef.current?.click()}
            ><Paperclip size={18} /></button>
            <textarea
              ref={inputRef}
              rows={2}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
              aria-label="Ask Nexus"
              placeholder="Ask Nexus a question or choose a tool above…"
              disabled={isLoading}
            />
            <button type="submit" aria-label="Send message" disabled={isLoading || !input.trim()}>
              <ArrowUp size={19} />
            </button>
          </form>
          <p className="composer-note">Nexus provides general legal information and draft templates. For legal advice about your situation, consult a qualified lawyer.</p>
        </footer>
      </section>
    </main>
  );
}
