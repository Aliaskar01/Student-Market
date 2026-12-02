import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  Check,
  CheckCheck,
  ExternalLink,
  Image as ImageIcon,
  MessageCircle,
  Send,
  Tag,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import {
  ApiError,
  apiFetch,
  getAccessToken,
  getInitials,
  getWebSocketUrl,
  refreshAccessToken,
  resolveMediaUrl,
} from '../lib/api';
import type {
  ChatConversationSummary,
  ChatListingSummary,
  ChatMessage,
  ListingDetail,
} from '../types';

const pastelColors = ['bg-blue-100', 'bg-green-100', 'bg-orange-100', 'bg-purple-100'];

function formatShortTime(iso?: string | null): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const now = new Date();
  const sameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate();
  if (sameDay) {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }
  return date.toLocaleDateString([], { month: 'short', day: 'numeric' });
}

function ReferencedProductCard({
  listing,
  compact = false,
  inverted = false,
  badgeText,
  onDismiss,
}: {
  listing: ChatListingSummary;
  compact?: boolean;
  inverted?: boolean;
  badgeText?: string;
  onDismiss?: () => void;
}) {
  const thumbUrl = resolveMediaUrl(listing.image_url);
  const fallbackColor = pastelColors[listing.listing_id % pastelColors.length];

  return (
    <div
      className={`rounded-xl border transition-colors ${
        inverted
          ? 'bg-white/15 border-white/25 text-white'
          : 'bg-gray-50 border-gray-200/80 text-gray-900'
      } ${compact ? 'p-2.5' : 'p-3'}`}
    >
      <div className="flex items-center gap-3 min-w-0">
        <Link
          to={`/product/${listing.listing_id}`}
          className={`${
            compact ? 'w-11 h-11' : 'w-12 h-12'
          } rounded-lg ${fallbackColor} shrink-0 overflow-hidden flex items-center justify-center`}
        >
          {thumbUrl ? (
            <img
              src={thumbUrl}
              alt={listing.title}
              className="w-full h-full object-cover"
            />
          ) : (
            <ImageIcon className="w-5 h-5 text-gray-500/50" />
          )}
        </Link>

        <div className="flex flex-col min-w-0 flex-1">
          {badgeText && (
            <span
              className={`text-[10px] font-bold uppercase tracking-wide ${
                inverted ? 'text-blue-100' : 'text-blue-600'
              }`}
            >
              {badgeText}
            </span>
          )}
          <Link
            to={`/product/${listing.listing_id}`}
            className={`text-xs sm:text-sm font-bold truncate hover:underline ${
              inverted ? 'text-white' : 'text-gray-900'
            }`}
          >
            {listing.title}
          </Link>
          <div className="flex items-center justify-between gap-2 mt-0.5">
            <span
              className={`text-xs font-bold ${
                inverted ? 'text-blue-100' : 'text-blue-600'
              }`}
            >
              {Number(listing.price).toLocaleString('ru-RU')} ₸
            </span>
            <Link
              to={`/product/${listing.listing_id}`}
              className={`inline-flex items-center gap-1 text-[11px] font-semibold shrink-0 hover:underline ${
                inverted ? 'text-blue-100' : 'text-blue-600'
              }`}
            >
              <span>View listing →</span>
              <ExternalLink className="w-3 h-3" />
            </Link>
          </div>
        </div>

        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Remove product attachment"
            className="p-1 text-gray-400 hover:text-gray-700 rounded-lg shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>
    </div>
  );
}

export default function ChatsPage() {
  const { user, refreshUnreadChatCount } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();

  const paramConvId = searchParams.get('conversation');
  const paramListingId = searchParams.get('listing');

  const [conversations, setConversations] = useState<ChatConversationSummary[]>([]);
  const [loadingConversations, setLoadingConversations] = useState(true);
  const [activeConvId, setActiveConvId] = useState<number | null>(
    paramConvId ? Number(paramConvId) || null : null
  );

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [pendingListing, setPendingListing] = useState<ChatListingSummary | null>(null);
  const [wsConnected, setWsConnected] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const activeConvIdRef = useRef<number | null>(activeConvId);
  activeConvIdRef.current = activeConvId;

  // Sync URL ?conversation= param
  useEffect(() => {
    const parsed = paramConvId ? Number(paramConvId) : null;
    if (parsed && !Number.isNaN(parsed)) {
      setActiveConvId(parsed);
    }
  }, [paramConvId]);

  // Load referenced listing summary when arriving from a product page (?listing=ID)
  useEffect(() => {
    const lid = paramListingId ? Number(paramListingId) : null;
    if (!lid || Number.isNaN(lid)) {
      setPendingListing(null);
      return;
    }
    let active = true;
    apiFetch<ListingDetail>(`/api/listings/${lid}`)
      .then((item) => {
        if (!active) return;
        setPendingListing({
          listing_id: item.listing_id,
          title: item.title,
          price: item.price,
          image_url: item.photos?.[0]?.image_reference || null,
          status: item.status,
        });
      })
      .catch(() => {
        if (active) setPendingListing(null);
      });
    return () => {
      active = false;
    };
  }, [paramListingId]);

  const loadConversations = useCallback(async (silent = false) => {
    if (!silent) setLoadingConversations(true);
    try {
      const list = await apiFetch<ChatConversationSummary[]>('/api/chats');
      setConversations(list);
    } catch (err) {
      if (!silent) {
        setError(
          err instanceof ApiError ? err.message : 'Unable to load your chats.'
        );
      }
    } finally {
      if (!silent) setLoadingConversations(false);
    }
  }, []);

  const loadMessages = useCallback(
    async (convId: number, silent = false) => {
      if (!silent) setLoadingMessages(true);
      try {
        const list = await apiFetch<ChatMessage[]>(`/api/chats/${convId}/messages`);
        setMessages(list);
        // Clear local unread count for this conversation immediately
        setConversations((prev) =>
          prev.map((c) =>
            c.conversation_id === convId ? { ...c, unread_count: 0 } : c
          )
        );
        refreshUnreadChatCount();
      } catch (err) {
        if (!silent) {
          setError(
            err instanceof ApiError ? err.message : 'Unable to load conversation messages.'
          );
        }
      } finally {
        if (!silent) setLoadingMessages(false);
      }
    },
    [refreshUnreadChatCount]
  );

  // Initial conversations load
  useEffect(() => {
    loadConversations(false);
  }, [loadConversations]);

  // Load active conversation messages
  useEffect(() => {
    if (activeConvId === null) {
      setMessages([]);
      return;
    }
    loadMessages(activeConvId, false);
  }, [activeConvId, loadMessages]);

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, activeConvId]);

  // Real-time WebSocket connection with automatic reconnect
  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;

    const connect = async () => {
      if (cancelled) return;
      let token = getAccessToken();
      if (!token) {
        token = await refreshAccessToken();
      }
      if (!token || cancelled) return;

      const url = `${getWebSocketUrl('/api/ws/chats')}?token=${encodeURIComponent(token)}`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (cancelled) return;
        setWsConnected(true);
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ping' }));
          }
        }, 25000);
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.type === 'new_message' && data.message) {
            const incoming = data.message as ChatMessage;
            const currentConv = activeConvIdRef.current;

            if (currentConv === incoming.conversation_id) {
              setMessages((prev) => {
                if (prev.some((m) => m.message_id === incoming.message_id)) {
                  return prev;
                }
                return [...prev, incoming];
              });
              // Mark incoming message read if it came from the other participant
              if (incoming.sender_id !== user.student_id) {
                loadMessages(incoming.conversation_id, true);
              }
            }
            loadConversations(true);
            refreshUnreadChatCount();
          } else if (data.type === 'messages_read') {
            if (activeConvIdRef.current === data.conversation_id) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.sender_id === user.student_id ? { ...m, is_read: true } : m
                )
              );
            }
          }
        } catch {
          // Ignore malformed event payloads
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (pingTimer !== null) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (!cancelled) {
          reconnectTimer = window.setTimeout(connect, 4000);
        }
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (pingTimer !== null) window.clearInterval(pingTimer);
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, [user, loadConversations, loadMessages, refreshUnreadChatCount]);

  // Graceful polling fallback when WebSocket is disconnected
  useEffect(() => {
    if (wsConnected) return;
    const poll = window.setInterval(() => {
      loadConversations(true);
      if (activeConvIdRef.current !== null) {
        loadMessages(activeConvIdRef.current, true);
      }
    }, 6000);
    return () => window.clearInterval(poll);
  }, [wsConnected, loadConversations, loadMessages]);

  const activeConversation = useMemo(
    () => conversations.find((c) => c.conversation_id === activeConvId) || null,
    [conversations, activeConvId]
  );

  // Sticky header product context: explicit pending product first, else latest product referenced in thread
  const headerListing = useMemo(() => {
    if (pendingListing) return pendingListing;
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].listing) return messages[i].listing;
    }
    return activeConversation?.latest_listing || null;
  }, [pendingListing, messages, activeConversation]);

  const handleSelectConversation = (convId: number) => {
    setActiveConvId(convId);
    setPendingListing(null);
    setError(null);
    setSearchParams({ conversation: String(convId) }, { replace: true });
  };

  const handleBackToList = () => {
    setActiveConvId(null);
    setPendingListing(null);
    setSearchParams({}, { replace: true });
  };

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeConvId || !draft.trim() || sending) return;

    const textToSend = draft.trim();
    const listingToAttach = pendingListing?.listing_id ?? null;

    setSending(true);
    setError(null);
    try {
      const created = await apiFetch<ChatMessage>(
        `/api/chats/${activeConvId}/messages`,
        {
          method: 'POST',
          body: JSON.stringify({
            content: textToSend,
            listing_id: listingToAttach,
          }),
        }
      );
      setDraft('');
      if (listingToAttach !== null) {
        setPendingListing(null);
        setSearchParams({ conversation: String(activeConvId) }, { replace: true });
      }
      setMessages((prev) =>
        prev.some((m) => m.message_id === created.message_id)
          ? prev
          : [...prev, created]
      );
      loadConversations(true);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to send message. Please try again.'
      );
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="py-5 sm:py-8">
      <div className="flex items-center justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-gray-900">Chats</h1>
          <p className="text-sm text-gray-500">
            Separate direct conversations with buyers and sellers on campus.
          </p>
        </div>

        <span
          className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border ${
            wsConnected
              ? 'bg-green-50 text-green-700 border-green-200'
              : 'bg-gray-100 text-gray-600 border-gray-200'
          }`}
        >
          <span
            className={`w-2 h-2 rounded-full ${
              wsConnected ? 'bg-green-500' : 'bg-gray-400'
            }`}
          />
          {wsConnected ? 'Live' : 'Syncing'}
        </span>
      </div>

      {error && (
        <div className="mb-4 p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">
          {error}
        </div>
      )}

      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden flex h-[calc(100vh-13rem)] min-h-[480px] max-h-[760px]">
        {/* Left Sidebar: Conversations List */}
        <aside
          className={`${
            activeConvId !== null ? 'hidden md:flex' : 'flex'
          } w-full md:w-80 lg:w-96 border-r border-gray-100 flex-col shrink-0`}
        >
          <div className="px-4 py-3.5 border-b border-gray-100 flex items-center justify-between">
            <span className="text-sm font-bold text-gray-900">
              Messages ({conversations.length})
            </span>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-gray-100">
            {loadingConversations ? (
              <div className="p-8 text-center text-sm text-gray-500">
                Loading conversations...
              </div>
            ) : conversations.length === 0 ? (
              <div className="p-8 text-center flex flex-col items-center gap-3 text-gray-500">
                <div className="w-12 h-12 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center">
                  <MessageCircle className="w-6 h-6" />
                </div>
                <p className="text-sm font-semibold text-gray-700">No conversations yet</p>
                <p className="text-xs text-gray-500 max-w-[220px] leading-relaxed">
                  Open any listing and click <strong>Contact seller</strong> to start a direct chat.
                </p>
                <Link
                  to="/"
                  className="mt-1 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold transition-colors"
                >
                  Browse marketplace
                </Link>
              </div>
            ) : (
              conversations.map((conv) => {
                const isSelected = conv.conversation_id === activeConvId;
                const initials = getInitials(conv.other_user.full_name);
                const lastPreview = conv.last_message_content
                  ? `${
                      conv.last_message_sender_id === user?.student_id ? 'You: ' : ''
                    }${conv.last_message_content}`
                  : 'No messages yet — say hi!';

                return (
                  <button
                    type="button"
                    key={conv.conversation_id}
                    onClick={() => handleSelectConversation(conv.conversation_id)}
                    className={`w-full text-left p-4 flex items-start gap-3 transition-colors ${
                      isSelected ? 'bg-blue-50/70' : 'hover:bg-gray-50'
                    }`}
                  >
                    <div className="w-10 h-10 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center text-xs font-bold shrink-0">
                      {initials}
                    </div>

                    <div className="flex flex-col min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-sm text-gray-900 truncate">
                          {conv.other_user.full_name}
                        </span>
                        <span className="text-[11px] text-gray-400 shrink-0">
                          {formatShortTime(conv.last_message_at || conv.updated_at)}
                        </span>
                      </div>

                      <span className="text-[11px] text-gray-400 truncate">
                        {conv.other_user.university}
                      </span>

                      <div className="flex items-center justify-between gap-2 mt-1">
                        <span
                          className={`text-xs truncate ${
                            conv.unread_count > 0
                              ? 'font-semibold text-gray-900'
                              : 'text-gray-500'
                          }`}
                        >
                          {lastPreview}
                        </span>
                        {conv.unread_count > 0 && (
                          <span className="min-w-[20px] h-5 px-1.5 rounded-full bg-blue-600 text-white text-[11px] font-bold inline-flex items-center justify-center shrink-0">
                            {conv.unread_count}
                          </span>
                        )}
                      </div>

                      {conv.latest_listing && (
                        <span className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 bg-blue-50 px-2 py-0.5 rounded-md self-start max-w-full truncate">
                          <Tag className="w-3 h-3 shrink-0" />
                          <span className="truncate">{conv.latest_listing.title}</span>
                        </span>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* Right Pane: Active Chat Window */}
        <section
          className={`${
            activeConvId === null ? 'hidden md:flex' : 'flex'
          } flex-1 flex-col min-w-0 bg-gray-50/40`}
        >
          {activeConvId === null ? (
            <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-gray-500 gap-3">
              <div className="w-14 h-14 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center">
                <MessageCircle className="w-7 h-7" />
              </div>
              <p className="font-bold text-gray-800">Select a conversation</p>
              <p className="text-sm text-gray-500 max-w-xs">
                Choose a student on the left to read messages, discuss item condition, or arrange a campus pickup.
              </p>
            </div>
          ) : (
            <>
              {/* Chat Header */}
              <div className="bg-white border-b border-gray-100 px-4 py-3 flex items-center gap-3">
                <button
                  type="button"
                  onClick={handleBackToList}
                  className="md:hidden inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-bold text-blue-600 hover:bg-blue-50 shrink-0"
                >
                  <ArrowLeft className="w-4 h-4" />
                  <span>Chats</span>
                </button>

                <div className="w-9 h-9 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center text-xs font-bold shrink-0">
                  {getInitials(activeConversation?.other_user.full_name)}
                </div>

                <div className="flex flex-col min-w-0">
                  <span className="font-bold text-sm text-gray-900 truncate">
                    {activeConversation?.other_user.full_name || 'Student'}
                  </span>
                  <span className="text-xs text-gray-500 truncate">
                    {activeConversation?.other_user.university || 'Campus member'}
                  </span>
                </div>
              </div>

              {/* Sticky Product Reference Banner */}
              {headerListing && (
                <div className="bg-white border-b border-gray-100 px-4 py-2.5">
                  <ReferencedProductCard
                    listing={headerListing}
                    compact
                    badgeText={
                      pendingListing
                        ? 'Referenced listing · attaches to your next message'
                        : 'Discussing listing'
                    }
                    onDismiss={
                      pendingListing
                        ? () => {
                            setPendingListing(null);
                            if (activeConvId) {
                              setSearchParams(
                                { conversation: String(activeConvId) },
                                { replace: true }
                              );
                            }
                          }
                        : undefined
                    }
                  />
                </div>
              )}

              {/* Messages Feed */}
              <div className="flex-1 overflow-y-auto px-4 py-4 flex flex-col gap-3">
                {loadingMessages ? (
                  <div className="py-12 text-center text-sm text-gray-500">
                    Loading messages...
                  </div>
                ) : messages.length === 0 ? (
                  <div className="my-auto py-8 text-center text-sm text-gray-500 flex flex-col items-center gap-2">
                    <p className="font-semibold text-gray-700">
                      Start the conversation with{' '}
                      {activeConversation?.other_user.full_name || 'this seller'}
                    </p>
                    <p className="text-xs text-gray-500 max-w-xs">
                      Ask about item availability, condition, or where to meet on campus.
                    </p>
                  </div>
                ) : (
                  messages.map((msg) => {
                    const isMine = msg.sender_id === user?.student_id;
                    return (
                      <div
                        key={msg.message_id}
                        className={`flex flex-col ${isMine ? 'items-end' : 'items-start'}`}
                      >
                        <div
                          className={`max-w-[85%] sm:max-w-[72%] rounded-2xl px-4 py-2.5 shadow-2xs flex flex-col gap-2 ${
                            isMine
                              ? 'bg-blue-600 text-white rounded-br-sm'
                              : 'bg-white border border-gray-200/80 text-gray-900 rounded-bl-sm'
                          }`}
                        >
                          {msg.listing && (
                            <ReferencedProductCard
                              listing={msg.listing}
                              compact
                              inverted={isMine}
                            />
                          )}
                          <p className="text-sm whitespace-pre-wrap break-words leading-relaxed">
                            {msg.content}
                          </p>
                          <div
                            className={`flex items-center justify-end gap-1 text-[10px] ${
                              isMine ? 'text-blue-100' : 'text-gray-400'
                            }`}
                          >
                            <span>{formatShortTime(msg.created_at)}</span>
                            {isMine &&
                              (msg.is_read ? (
                                <CheckCheck className="w-3.5 h-3.5" />
                              ) : (
                                <Check className="w-3.5 h-3.5" />
                              ))}
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
                <div ref={messagesEndRef} />
              </div>

              {/* Message Composer */}
              <form
                onSubmit={handleSendMessage}
                className="bg-white border-t border-gray-100 p-3 sm:p-4 flex items-center gap-2.5"
              >
                <input
                  type="text"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder={
                    pendingListing
                      ? `Ask about "${pendingListing.title}"...`
                      : 'Write a message...'
                  }
                  maxLength={2000}
                  className="flex-1 px-4 py-3 rounded-xl border border-gray-200 focus:border-blue-600 focus:outline-none text-base sm:text-sm text-gray-900"
                />
                <button
                  type="submit"
                  disabled={sending || !draft.trim()}
                  aria-label="Send message"
                  className="inline-flex items-center justify-center gap-1.5 px-4 sm:px-5 py-3 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white rounded-xl text-sm font-bold transition-colors shrink-0 shadow-sm"
                >
                  <Send className="w-4 h-4" />
                  <span className="hidden sm:inline">Send</span>
                </button>
              </form>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
