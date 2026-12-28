export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
}

export interface Conversation {
  id: string;
  messages: Message[];
  updatedAt: string;
}

const historyKey = "nexus.conversations.v1";
const activeKey = "nexus.active-conversation.v1";
const historyEvent = "nexus-history-change";
let unsavedHistory: string | null = null;
let unsavedActive: string | undefined;

export const emptyHistory = () => "[]";
export const emptyActive = () => "";

export function historySnapshot() {
  try {
    return unsavedHistory ?? localStorage.getItem(historyKey) ?? emptyHistory();
  } catch {
    return unsavedHistory ?? emptyHistory();
  }
}

export function activeSnapshot() {
  try {
    return unsavedActive ?? sessionStorage.getItem(activeKey) ?? emptyActive();
  } catch {
    return unsavedActive ?? emptyActive();
  }
}

export function subscribeHistory(listener: () => void) {
  window.addEventListener(historyEvent, listener);
  window.addEventListener("storage", listener);
  return () => {
    window.removeEventListener(historyEvent, listener);
    window.removeEventListener("storage", listener);
  };
}

export function parseHistory(snapshot: string): Conversation[] {
  try {
    const saved = JSON.parse(snapshot);
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

export function activateConversation(id: string) {
  try {
    if (id) sessionStorage.setItem(activeKey, id);
    else sessionStorage.removeItem(activeKey);
    unsavedActive = undefined;
  } catch {
    unsavedActive = id;
  }
  window.dispatchEvent(new Event(historyEvent));
}

function writeHistory(conversations: Conversation[]) {
  const snapshot = JSON.stringify(conversations);
  try {
    if (conversations.length) localStorage.setItem(historyKey, snapshot);
    else localStorage.removeItem(historyKey);
    unsavedHistory = null;
  } catch {
    unsavedHistory = snapshot;
  }
  window.dispatchEvent(new Event(historyEvent));
  return unsavedHistory === null;
}

export function addMessages(id: string, messages: Message[]) {
  const history = parseHistory(historySnapshot());
  const previous = history.find((item) => item.id === id)?.messages ?? [];
  return writeHistory([
    { id, messages: [...previous, ...messages], updatedAt: new Date().toISOString() },
    ...history.filter((item) => item.id !== id),
  ]);
}

export function removeConversation(id: string) {
  return writeHistory(parseHistory(historySnapshot()).filter((item) => item.id !== id));
}
