import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, ArrowDown, ArrowDownLeft, ArrowUpRight, BookOpen, Check, CircleAlert,
  Clock3, Phone, Plus, RefreshCw, Search, UserRound, UserRoundPlus, Wallet, X,
} from "lucide-react";
import { ApiError, billing, type Operation, type OperationPage, type Subscriber } from "./api";
import "./style.css";

const emptyPage: OperationPage = { items: [], next_cursor: null };
const numberFormat = new Intl.NumberFormat("ru-RU");
const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
});
const demoId = new URLSearchParams(location.search).get("subscriber");

function formatMoney(value: string) {
  const [rubles, cents] = value.split(".");
  return `${numberFormat.format(BigInt(rubles))},${cents}`;
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Произошла ошибка при обработке запроса.";
}

function Notice({ children, success = false }: { children: ReactNode; success?: boolean }) {
  const Icon = success ? Check : CircleAlert;
  return (
    <div className={success ? "notice success" : "notice error"} role={success ? "status" : "alert"}>
      <Icon size={17} aria-hidden="true" />
      <span>{children}</span>
    </div>
  );
}

function CreateDialog({
  busy, error, onClose, onCreate,
}: {
  busy: boolean; error: string; onClose: () => void; onCreate: (name: string, phone: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    onCreate(String(values.get("name")), String(values.get("phone")));
  }
  return (
    <dialog ref={dialog} aria-labelledby="create-title" onClose={onClose} onCancel={(event) => {
      if (busy) event.preventDefault();
    }}>
      <div className="dialog-heading">
        <h2 id="create-title">Новый абонент</h2>
        <button className="icon-button" aria-label="Закрыть" onClick={onClose} disabled={busy}><X size={20} /></button>
      </div>
      <form className="stack" onSubmit={submit}>
        <label>Имя<input name="name" required maxLength={100} placeholder="Анна Смирнова" autoFocus /></label>
        <label>Номер телефона<input name="phone" type="tel" required maxLength={40} placeholder="+7 999 000-00-02" /></label>
        {error && <Notice>{error}</Notice>}
        <button className="button primary" disabled={busy}>{busy ? "Сохранение…" : "Создать абонента"}</button>
      </form>
    </dialog>
  );
}

function History({
  subscriber, page, busy, error, onMore, onRefresh,
}: {
  subscriber: Subscriber; page: OperationPage; busy: boolean; error: string;
  onMore: () => void; onRefresh: () => void;
}) {
  return (
    <section className="panel history" aria-labelledby="history-title">
      <div className="history-heading">
        <div className="section-title"><Clock3 size={20} /><h2 id="history-title">История операций</h2></div>
        <button className="button plain" onClick={onRefresh} disabled={busy}><RefreshCw size={16} /> Обновить</button>
      </div>
      {error && <div className="history-error"><Notice>{error}</Notice></div>}
      {page.items.length > 0 ? (
        <div className="table-wrap">
          <table aria-label={`Операции абонента ${subscriber.name}`}>
            <thead><tr><th scope="col">Операция</th><th scope="col">Дата и время</th><th scope="col">Сумма</th><th scope="col">Баланс после</th></tr></thead>
            <tbody>{page.items.map((item) => {
              const credit = item.type === "top_up";
              const Icon = credit ? ArrowDownLeft : ArrowUpRight;
              return (
                <tr key={item.id}>
                  <td><div className="entry">
                    <span className={credit ? "entry-icon credit" : "entry-icon debit"}><Icon size={18} /></span>
                    <div><strong>{credit ? "Пополнение" : "Списание"}</strong><span>{item.description}</span></div>
                  </div></td>
                  <td className="date"><time dateTime={item.created_at}>{dateFormat.format(new Date(item.created_at))}</time></td>
                  <td className={credit ? "value positive" : "value"}>{credit ? "+" : "−"}{formatMoney(item.amount)} ₽</td>
                  <td className="value">{formatMoney(item.balance_after)} ₽</td>
                </tr>
              );
            })}</tbody>
          </table>
        </div>
      ) : !error && <div className="empty-history">У абонента пока нет операций.</div>}
      {page.next_cursor !== null && (
        <div className="history-footer">
          <button className="button secondary" onClick={onMore} disabled={busy}>Показать ещё <ArrowDown size={16} /></button>
        </div>
      )}
    </section>
  );
}

function App() {
  const [mode, setMode] = useState<"phone" | "id">(demoId ? "id" : "phone");
  const [query, setQuery] = useState(demoId ?? "");
  const [subscriber, setSubscriber] = useState<Subscriber | null>(null);
  const [page, setPage] = useState<OperationPage>(emptyPage);
  const [type, setType] = useState<Operation["type"]>("top_up");
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState<"find" | "create" | "money" | "history" | null>(null);
  const [creating, setCreating] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [createError, setCreateError] = useState("");
  const [operationError, setOperationError] = useState("");
  const [historyError, setHistoryError] = useState("");
  const [success, setSuccess] = useState("");
  const pendingRequests = useRef(new Map<string, string>());

  function clearForm() {
    setAmount("");
    setDescription("");
    setOperationError("");
    setSuccess("");
  }

  async function selectSubscriber(found: Subscriber) {
    setSubscriber(found);
    setPage(emptyPage);
    setHistoryError("");
    clearForm();
    try {
      setPage(await billing.history(found.id));
    } catch (error) {
      setHistoryError(errorText(error));
    }
  }

  async function find(kind: "phone" | "id", value: string) {
    setBusy("find");
    setSearchError("");
    setSubscriber(null);
    try {
      await selectSubscriber(await (kind === "id" ? billing.byId(value) : billing.byPhone(value)));
    } catch (error) {
      setSearchError(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  useEffect(() => {
    if (demoId) void find("id", demoId);
  }, []);

  async function create(name: string, phone: string) {
    setBusy("create");
    setCreateError("");
    try {
      const found = await billing.create(name, phone);
      setCreating(false);
      setSearchError("");
      setMode("phone");
      setQuery(found.phone);
      await selectSubscriber(found);
    } catch (error) {
      setCreateError(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  async function refresh(id: number) {
    const [current, history] = await Promise.all([billing.byId(id), billing.history(id)]);
    setSubscriber(current);
    setPage(history);
  }

  async function transact(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!subscriber || busy) return;

    setBusy("money");
    setOperationError("");
    setHistoryError("");
    setSuccess("");
    const value = amount.trim().replace(",", ".");
    const note = type === "charge" ? description.trim() : "";
    const intent = JSON.stringify([subscriber.id, type, value, note]);
    try {
      const key = pendingRequests.current.get(intent) ?? crypto.randomUUID();
      pendingRequests.current.set(intent, key);
      await billing.apply(subscriber.id, type, value, note, key);
      pendingRequests.current.delete(intent);
      clearForm();
      setSuccess(type === "top_up" ? "Баланс пополнен." : "Списание выполнено.");
      try {
        await refresh(subscriber.id);
      } catch (error) {
        setHistoryError(`Операция проведена. Обновите баланс и историю. ${errorText(error)}`);
      }
    } catch (error) {
      if (error instanceof ApiError && error.status < 500) pendingRequests.current.delete(intent);
      setOperationError(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  async function loadHistory(more: boolean) {
    if (!subscriber || busy) return;
    setBusy("history");
    setHistoryError("");
    try {
      if (more && page.next_cursor !== null) {
        const next = await billing.history(subscriber.id, page.next_cursor);
        setPage({ items: [...page.items, ...next.items], next_cursor: next.next_cursor });
      } else {
        await refresh(subscriber.id);
      }
    } catch (error) {
      setHistoryError(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  function switchMode(next: "phone" | "id") {
    if (next === mode) return;
    setMode(next);
    setQuery("");
    setSearchError("");
  }

  return (
    <>
      <header className="app-header">
        <div className="shell header-inner">
          <div className="brand"><span className="brand-icon"><Activity size={22} /></span> Биллинг</div>
          <a className="button plain api-link" href="/docs" target="_blank" rel="noreferrer"><BookOpen size={17} /> API</a>
        </div>
      </header>
      <main className="shell main">
        <div className="page-heading">
          <div><h1>Баланс абонента</h1><p>Панель оператора</p></div>
          <button className="button secondary" disabled={!!busy} onClick={() => { setCreateError(""); setCreating(true); }}>
            <UserRoundPlus size={18} /> Новый абонент
          </button>
        </div>

        <section className="panel search-panel" aria-labelledby="search-title">
          <div className="section-title"><Search size={19} /><h2 id="search-title">Поиск абонента</h2></div>
          <form className="search-form" onSubmit={(event) => { event.preventDefault(); void find(mode, query.trim()); }}>
            <div className="switch" role="group" aria-label="Способ поиска">
              <button type="button" aria-pressed={mode === "phone"} disabled={!!busy} onClick={() => switchMode("phone")}>По телефону</button>
              <button type="button" aria-pressed={mode === "id"} disabled={!!busy} onClick={() => switchMode("id")}>По ID</button>
            </div>
            <input aria-label={mode === "phone" ? "Номер телефона" : "ID абонента"} required
              type={mode === "phone" ? "tel" : "text"} inputMode={mode === "phone" ? "tel" : "numeric"}
              maxLength={mode === "phone" ? 40 : 19} placeholder={mode === "phone" ? "+7 999 000-00-01" : "Например, 1"}
              value={query} onChange={(event) => setQuery(event.target.value)} disabled={!!busy} />
            <button className="button primary" disabled={!!busy}><Search size={17} /> {busy === "find" ? "Поиск…" : "Найти"}</button>
          </form>
          {searchError && <Notice>{searchError}</Notice>}
        </section>

        {subscriber ? (
          <>
            <div className="workspace">
              <section className="balance-card" aria-label="Баланс и данные абонента">
                <div className="balance-label"><Wallet size={19} /> Текущий баланс</div>
                <div className="balance-figure" aria-live="polite">{formatMoney(subscriber.balance)} <span>₽</span></div>
                <div className="account">
                  <span className="account-avatar"><UserRound size={21} /></span>
                  <div className="account-data"><strong>{subscriber.name}</strong><span><Phone size={13} /> {subscriber.phone}</span></div>
                  <span className="account-id">ID {subscriber.id}</span>
                </div>
              </section>
              <section className="panel transaction" aria-labelledby="transaction-title">
                <div className="section-title"><Activity size={20} /><h2 id="transaction-title">Новая операция</h2></div>
                <div className="switch operation-switch" role="group" aria-label="Вид операции">
                  <button type="button" aria-pressed={type === "top_up"} disabled={!!busy}
                    onClick={() => { setType("top_up"); setOperationError(""); setSuccess(""); }}><Plus size={17} /> Пополнение</button>
                  <button type="button" aria-pressed={type === "charge"} disabled={!!busy}
                    onClick={() => { setType("charge"); setOperationError(""); setSuccess(""); }}><ArrowUpRight size={17} /> Списание</button>
                </div>
                <form className="stack" onSubmit={transact}>
                  <label>Сумма
                    <span className="amount-input"><input required inputMode="decimal" maxLength={15} placeholder="0,00"
                      value={amount} onChange={(event) => setAmount(event.target.value)} disabled={!!busy} /><span aria-hidden="true">₽</span></span>
                  </label>
                  {type === "charge" && <label>Описание<input required maxLength={250}
                    placeholder="Например, абонентская плата" value={description}
                    onChange={(event) => setDescription(event.target.value)} disabled={!!busy} /></label>}
                  {operationError && <Notice>{operationError}</Notice>}
                  {success && <Notice success>{success}</Notice>}
                  <button className={type === "charge" ? "button charge-button" : "button primary"} disabled={!!busy}>
                    {busy === "money" ? "Выполняется…" : type === "top_up" ? "Пополнить баланс" : "Списать с баланса"}
                  </button>
                </form>
              </section>
            </div>
            <History subscriber={subscriber} page={page} busy={!!busy} error={historyError}
              onMore={() => void loadHistory(true)} onRefresh={() => void loadHistory(false)} />
          </>
        ) : (
          <section className="panel blank">
            <span className="empty-icon"><UserRound size={28} /></span>
            <h2>{busy === "find" ? "Поиск абонента…" : "Выберите абонента"}</h2>
            {busy !== "find" && <p>Найдите абонента или создайте новый профиль, чтобы открыть его баланс и историю.</p>}
          </section>
        )}
      </main>
      {creating && <CreateDialog busy={busy === "create"} error={createError}
        onCreate={create} onClose={() => setCreating(false)} />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
