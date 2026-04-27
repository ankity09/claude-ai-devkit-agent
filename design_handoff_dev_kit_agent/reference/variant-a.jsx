/* global React, useChat, MessagePart, Composer, AvatarUser, AvatarAI, SAMPLE_THREADS, useTweaks, TweaksPanel, TweakSection, TweakToggle */
// Variation A — Refined Claude-like
// Centered conversation, slim sidebar, strong typography hierarchy.
// The "polished baseline" — what Claude.ai would look like wearing DuBois.

const TWEAK_DEFAULTS = /*EDITMODE-BEGIN*/{
  "dark": false
}/*EDITMODE-END*/;

const aStyles = {
  shell: { display: 'flex', height: '100vh', width: '100vw', background: 'var(--background)', color: 'var(--foreground)', overflow: 'hidden' },
  sidebar: { width: 248, flexShrink: 0, borderRight: '1px solid var(--border)', background: 'var(--secondary)', display: 'flex', flexDirection: 'column' },
  brand: { display: 'flex', alignItems: 'center', gap: 10, padding: '14px 16px', borderBottom: '1px solid var(--border)' },
  brandMark: { width: 22, height: 22, borderRadius: 5, display: 'grid', placeItems: 'center', background: '#FF3621' },
  brandText: { fontSize: 13, fontWeight: 600, letterSpacing: '-0.01em' },
  brandSub: { fontSize: 11, color: 'var(--muted-foreground)' },
  newBtn: { margin: '12px 12px 8px', padding: '8px 12px', display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 600, color: 'var(--foreground)', background: 'var(--background)', border: '1px solid var(--border)', borderRadius: 6, cursor: 'pointer', boxShadow: 'var(--shadow-db-xs)' },
  searchBox: { margin: '0 12px 8px', padding: '6px 10px', display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: 'var(--muted-foreground)', background: 'var(--background)', border: '1px solid var(--border)', borderRadius: 4 },
  threads: { flex: 1, overflowY: 'auto', padding: '4px 8px 12px' },
  threadGroup: { padding: '12px 8px 4px', fontSize: 11, fontWeight: 600, color: 'var(--muted-foreground)', textTransform: 'uppercase', letterSpacing: '0.06em' },
  threadItem: (active) => ({ display: 'flex', flexDirection: 'column', gap: 2, padding: '8px 10px', borderRadius: 4, cursor: 'pointer',
    background: active ? 'rgba(34,114,180,0.10)' : 'transparent', color: active ? 'var(--primary)' : 'var(--foreground)' }),
  threadTitle: { fontSize: 13, fontWeight: 500, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' },
  threadMeta: { fontSize: 11, color: 'var(--muted-foreground)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', fontFamily: 'var(--font-mono)' },
  user: { padding: '10px 12px', borderTop: '1px solid var(--border)', display: 'flex', alignItems: 'center', gap: 10 },
  main: { flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 },
  mainHead: { display: 'flex', alignItems: 'center', gap: 12, padding: '10px 24px', borderBottom: '1px solid var(--border)', height: 48, flexShrink: 0 },
  mainTitle: { fontSize: 13, fontWeight: 600, color: 'var(--foreground)' },
  mainCrumb: { fontSize: 12, color: 'var(--muted-foreground)' },
  scope: { display: 'inline-flex', alignItems: 'center', gap: 6, padding: '3px 8px', borderRadius: 4, background: 'var(--blue-100)', border: '1px solid var(--blue-200)', color: 'var(--blue-700)', fontSize: 11, fontWeight: 500, fontFamily: 'var(--font-mono)' },
  conv: { flex: 1, overflowY: 'auto' },
  convInner: { maxWidth: 760, margin: '0 auto', padding: '32px 24px 200px' },
  msgRow: { display: 'flex', gap: 14, marginBottom: 28 },
  msgBody: { flex: 1, minWidth: 0 },
  msgRole: { fontSize: 12, fontWeight: 600, color: 'var(--foreground)', marginBottom: 6, display: 'flex', alignItems: 'center', gap: 8 },
  msgRoleSub: { fontSize: 11, color: 'var(--muted-foreground)', fontWeight: 400 },
  msgContent: { fontSize: 14, lineHeight: '24px', color: 'var(--foreground)', display: 'flex', flexDirection: 'column', gap: 12 },
  composerHolder: { position: 'absolute', bottom: 0, left: 0, right: 0, padding: '20px 24px 28px',
    background: 'linear-gradient(to top, var(--background) 60%, color-mix(in srgb, var(--background) 0%, transparent))' },
  composerInner: { maxWidth: 760, margin: '0 auto' },
  bottomNote: { textAlign: 'center', fontSize: 11, color: 'var(--muted-foreground)', marginTop: 8 },
  emptyHero: { maxWidth: 600, margin: '120px auto 0', textAlign: 'center' },
  emptyTitle: { fontSize: 28, fontWeight: 600, marginBottom: 8, letterSpacing: '-0.01em' },
  emptySub: { fontSize: 14, color: 'var(--muted-foreground)', marginBottom: 28 },
  emptyChips: { display: 'flex', gap: 8, justifyContent: 'center', flexWrap: 'wrap' },
};

function VariantA() {
  const { messages, streaming, send, stop } = useChat();
  const convRef = React.useRef(null);
  const [t, setTweak] = useTweaks(TWEAK_DEFAULTS);

  React.useEffect(() => {
    const el = convRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  React.useEffect(() => {
    document.documentElement.setAttribute('data-theme', t.dark ? 'dark' : 'light');
  }, [t.dark]);

  return (
    <div style={aStyles.shell}>
      <TweaksPanel title="Tweaks">
        <TweakSection label="Theme" />
        <TweakToggle label="Dark mode" value={t.dark} onChange={(v) => setTweak('dark', v)} />
      </TweaksPanel>
      {/* ─── Sidebar ─── */}
      <aside style={aStyles.sidebar}>
        <div style={aStyles.brand}>
          <div style={aStyles.brandMark}>
            <svg width="14" height="14" viewBox="0 0 16 16"><path fill="white" d="M3 2h4v4H3zM9 2h4v4H9zM3 8h4v4H3zM9 8h4v4H9z"/></svg>
          </div>
          <div>
            <div style={aStyles.brandText}>Dev Kit Agent</div>
            <div style={aStyles.brandSub}>Claude · Sonnet 4.6</div>
          </div>
        </div>

        <button style={aStyles.newBtn}>
          <svg width="12" height="12" viewBox="0 0 16 16"><path fill="currentColor" d="M7.25 1v6.25H1v1.5h6.25V15h1.5V8.75H15v-1.5H8.75V1z"/></svg>
          New chat
          <span style={{ marginLeft: 'auto', fontSize: 11, color: 'var(--muted-foreground)', fontWeight: 400, fontFamily: 'var(--font-mono)' }}>⌘K</span>
        </button>

        <div style={aStyles.searchBox}>
          <svg width="12" height="12" viewBox="0 0 16 16"><path fill="currentColor" fillRule="evenodd" d="M8 1a7 7 0 1 0 4.39 12.453l2.55 2.55 1.06-1.06-2.55-2.55A7 7 0 0 0 8 1M2.5 8a5.5 5.5 0 1 1 11 0 5.5 5.5 0 0 1-11 0" clipRule="evenodd"/></svg>
          Search chats
        </div>

        <div style={aStyles.threads} className="slim-scroll">
          <div style={aStyles.threadGroup}>Pinned</div>
          <div style={aStyles.threadItem(true)}>
            <div style={aStyles.threadTitle}>📌 Q3 revenue by region</div>
            <div style={aStyles.threadMeta}>execute_sql · 2m ago</div>
          </div>
          <div style={aStyles.threadGroup}>Today</div>
          {SAMPLE_THREADS.slice(1, 4).map(t => (
            <div key={t.id} style={aStyles.threadItem(false)}>
              <div style={aStyles.threadTitle}>{t.title}</div>
              <div style={aStyles.threadMeta}>{t.preview}</div>
            </div>
          ))}
          <div style={aStyles.threadGroup}>Earlier</div>
          {SAMPLE_THREADS.slice(4).map(t => (
            <div key={t.id} style={aStyles.threadItem(false)}>
              <div style={aStyles.threadTitle}>{t.title}</div>
              <div style={aStyles.threadMeta}>{t.preview} · {t.when}</div>
            </div>
          ))}
        </div>

        <div style={aStyles.user}>
          <div className="avatar avatar-user" style={{ width: 24, height: 24, fontSize: 11 }}>AY</div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>ankit_yadav</div>
            <div style={{ fontSize: 11, color: 'var(--muted-foreground)' }}>Workspace admin</div>
          </div>
          <svg width="14" height="14" viewBox="0 0 16 16" style={{ color: 'var(--muted-foreground)' }}><path fill="currentColor" d="M9 7.375A3.437 3.437 0 1 1 9 .5a3.437 3.437 0 0 1 0 6.875M13.688 8a3.438 3.438 0 1 0 0 6.875 3.438 3.438 0 0 0 0-6.875M4.313 8a3.437 3.437 0 1 0 0 6.875 3.437 3.437 0 0 0 0-6.875"/></svg>
        </div>
      </aside>

      {/* ─── Main ─── */}
      <main style={aStyles.main}>
        <header style={aStyles.mainHead}>
          <div style={aStyles.mainTitle}>Q3 revenue by region</div>
          <div style={{ flex: 1 }} />
          <div style={aStyles.scope}>
            <svg width="10" height="10" viewBox="0 0 16 16"><path fill="currentColor" fillRule="evenodd" d="M14 .75a.75.75 0 0 0-.75-.75H4.5A2.5 2.5 0 0 0 2 2.5v10.75A2.75 2.75 0 0 0 4.75 16h8.5a.75.75 0 0 0 .75-.75zM3.5 4.792v8.458c0 .69.56 1.25 1.25 1.25h7.75V5h-8c-.356 0-.694-.074-1-.208m9-1.292v-2h-8a1 1 0 0 0 0 2z" clipRule="evenodd"/></svg>
            ankit_yadav
          </div>
          <div style={aStyles.scope}>
            <svg width="10" height="10" viewBox="0 0 16 16"><path fill="currentColor" d="M4.03 12.06 5.091 11l-2.97-2.97 2.97-2.97L4.031 4 0 8.03zM12.091 4l4.03 4.03-4.03 4.03-1.06-1.06L14 8.03l-2.97-2.97z"/></svg>
            claude-agent-prod
          </div>
          <button className="composer-chip">
            <svg width="12" height="12" viewBox="0 0 16 16"><path fill="currentColor" d="M3.97 5.03 8 1l4.03 4.03-1.06 1.061-2.22-2.22v7.19h-1.5V3.87l-2.22 2.22z"/><path fill="currentColor" d="M2.5 13.56v-6.5H1v7.25c0 .415.336.75.75.75h12.5a.75.75 0 0 0 .75-.75V7.06h-1.5v6.5z"/></svg>
            Share
          </button>
        </header>

        <div style={{ position: 'relative', flex: 1, overflow: 'hidden' }}>
          <div ref={convRef} style={aStyles.conv} className="slim-scroll">
            <div style={aStyles.convInner}>
              {messages.map(m => (
                <div key={m.id} style={aStyles.msgRow}>
                  {m.role === 'user' ? <AvatarUser /> : <AvatarAI />}
                  <div style={aStyles.msgBody}>
                    <div style={aStyles.msgRole}>
                      {m.role === 'user' ? 'You' : 'Dev Kit Agent'}
                      {m.role === 'assistant' && <span style={aStyles.msgRoleSub}>· Claude Sonnet 4.6</span>}
                    </div>
                    <div style={aStyles.msgContent}>
                      {m.parts.map((p, i) => (
                        <MessagePart key={i} part={p} streaming={m._streaming && i === m.parts.length - 1 && p.type === 'text'} />
                      ))}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div style={aStyles.composerHolder}>
            <div style={aStyles.composerInner}>
              <Composer onSend={send} streaming={streaming} onStop={stop} />
              <div style={aStyles.bottomNote}>
                Always review responses. The agent can read and modify your workspace under <span style={{ fontFamily: 'var(--font-mono)' }}>ankit_yadav</span>.
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

window.VariantA = VariantA;
