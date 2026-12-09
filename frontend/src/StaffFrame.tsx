// Case workspace adapted from Astryx page/dual-panel patterns, using responsive stacks.
import { useEffect, useRef, useState } from "react";
import { makeApi, json, commandKey, message } from "./api";
import {
  AppGate,
  Button,
  DateField,
  Divider,
  ErrorBox,
  Frame,
  Heading,
  HStack,
  Notice,
  RequestSummary,
  Section,
  StationField,
  Text,
  TextArea,
  TextInput,
  Timeline,
  VStack,
  borderBottom,
  dateLabel,
  statusLabel,
  today,
} from "./components";
import type { Candidate, Item, LostRequest, Page, Station } from "./types";

const api = makeApi("staff");
export default function StaffApp() {
  return <AppGate portal="staff">{() => <StaffWorkspace />}</AppGate>;
}

function StaffWorkspace() {
  const [tab, setTab] = useState<"requests" | "items" | "new">("requests");
  const [stations, setStations] = useState<Station[]>([]);
  const [requests, setRequests] = useState<Page<LostRequest>>({
    items: [],
    total: 0,
    offset: 0,
    limit: 30,
  });
  const [items, setItems] = useState<Page<Item>>({
    items: [],
    total: 0,
    offset: 0,
    limit: 30,
  });
  const [selected, setSelected] = useState<LostRequest | null>(null);
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [clarification, setClarification] = useState("");
  const selectionEpoch = useRef(0);
  async function refresh(nextOffset = offset) {
    const suffix =
      "?limit=30&offset=" + nextOffset + "&q=" + encodeURIComponent(q);
    if (tab === "items")
      setItems(await api<Page<Item>>("/staff/items" + suffix));
    else if (tab === "requests")
      setRequests(await api<Page<LostRequest>>("/staff/requests" + suffix));
  }
  useEffect(() => {
    const c = new AbortController();
    api<Station[]>("/stations", { signal: c.signal })
      .then(setStations)
      .catch((e) => {
        if (!c.signal.aborted) setError(message(e));
      });
    return () => c.abort();
  }, []);
  useEffect(() => {
    setError("");
    refresh().catch((e) => setError(message(e)));
  }, [tab, offset]);
  useEffect(() => {
    if (tab !== "requests" || busy) return;
    const c = new AbortController();
    const timer = window.setInterval(() => {
      if (document.visibilityState !== "visible") return;
      api<Page<LostRequest>>(
        "/staff/requests?limit=30&offset=" +
          offset +
          "&q=" +
          encodeURIComponent(q),
        { signal: c.signal },
      )
        .then(setRequests)
        .catch((e) => {
          if (!c.signal.aborted) setError(message(e));
        });
      const epoch = selectionEpoch.current;
      if (selected)
        api<LostRequest>("/staff/requests/" + selected.id, { signal: c.signal })
          .then((r) => {
            if (!c.signal.aborted && selectionEpoch.current === epoch)
              setSelected(r);
          })
          .catch((e) => {
            if (!c.signal.aborted) setError(message(e));
          });
    }, 5000);
    return () => {
      clearInterval(timer);
      c.abort();
    };
  }, [tab, selected?.id, busy, offset, q]);
  async function select(r: LostRequest) {
    if (busy) return;
    const epoch = ++selectionEpoch.current;
    setError("");
    setNotice("");
    if (selected?.id !== r.id) setClarification("");
    setSelected(r);
    try {
      const detail = await api<LostRequest>("/staff/requests/" + r.id);
      if (selectionEpoch.current === epoch) setSelected(detail);
    } catch (e) {
      if (selectionEpoch.current === epoch) setError(message(e));
    }
  }
  async function action(cid: string, action: string, note = "") {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      setSelected(
        await api<LostRequest>(
          "/staff/candidates/" + cid + "/actions",
          json("POST", { action, note }),
        ),
      );
      await refresh();
      setNotice("Действие сохранено в журнале.");
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  function changeTab(next: typeof tab) {
    if (busy) return;
    ++selectionEpoch.current;
    setTab(next);
    setOffset(0);
    setQ("");
    setError("");
    setNotice("");
  }
  const page = tab === "items" ? items : requests;
  return (
    <Frame wide>
      <VStack gap={2}>
        <Heading level={1}>Работа с находками и обращениями</Heading>
        <Text color="secondary">
          Совпадение описаний помогает поиску. Принадлежность проверяется
          отдельно.
        </Text>
      </VStack>
      <HStack as="nav" aria-label="Разделы кабинета" gap={2} wrap="wrap">
        <Button
          label="Обращения"
          variant={tab === "requests" ? "primary" : "ghost"}
          onClick={() => changeTab("requests")}
          aria-pressed={tab === "requests"}
        />
        <Button
          label="Каталог находок"
          variant={tab === "items" ? "primary" : "ghost"}
          onClick={() => changeTab("items")}
          aria-pressed={tab === "items"}
        />
        <Button
          label="Зарегистрировать находку"
          variant={tab === "new" ? "primary" : "secondary"}
          onClick={() => changeTab("new")}
        />
      </HStack>
      <ErrorBox error={error} />
      {notice && <Notice>{notice}</Notice>}
      {tab === "new" ? (
        <Section padding={6}>
          <VStack gap={5}>
            <Heading level={2}>Новая синтетическая находка</Heading>
            <ItemForm
              stations={stations}
              onCreated={(item) => {
                changeTab("items");
                setNotice(
                  "Находка " +
                    item.code +
                    " сохранена. Началось сопоставление с активными обращениями.",
                );
              }}
            />
          </VStack>
        </Section>
      ) : (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setOffset(0);
              refresh(0).catch((e) => setError(message(e)));
            }}
          >
            <HStack gap={3} wrap="wrap" vAlign="end">
              <VStack style={{ flex: "1 1 16rem" }}>
                <TextInput
                  label={
                    tab === "items"
                      ? "Поиск по описанию или номеру находки"
                      : "Поиск по описанию обращения"
                  }
                  type="search"
                  value={q}
                  onChange={setQ}
                />
              </VStack>
              <Button label="Найти" variant="secondary" type="submit" />
              <Button
                label="Обновить данные"
                variant="ghost"
                onClick={() => {
                  refresh().catch((e) => setError(message(e)));
                  if (selected && tab === "requests") select(selected);
                }}
              />
            </HStack>
          </form>
          <HStack gap={6} wrap="wrap" vAlign="start">
            {tab === "requests" ? (
              <>
                <VStack gap={2} style={{ flex: "1 1 18rem", minWidth: 0 }}>
                  <Text type="supporting">Обращений: {requests.total}</Text>
                  {requests.items.length === 0 ? (
                    <Notice>
                      Обращений пока нет. Создайте обращение в кабинете
                      пассажира.
                    </Notice>
                  ) : (
                    <VStack as="ul">
                      {requests.items.map((r) => (
                        <VStack
                          as="li"
                          key={r.id}
                          gap={2}
                          paddingBlock={4}
                          style={borderBottom}
                        >
                          <HStack justify="between" gap={2} wrap="wrap">
                            <Button
                              label={r.number}
                              variant={
                                selected?.id === r.id ? "secondary" : "ghost"
                              }
                              onClick={() => select(r)}
                            />
                            <Text type="supporting">
                              {statusLabel[r.status]}
                            </Text>
                          </HStack>
                          <Text maxLines={2}>{r.description}</Text>
                          <Text type="supporting">
                            {r.owner} / {dateLabel(r.lost_from)}
                          </Text>
                        </VStack>
                      ))}
                    </VStack>
                  )}
                </VStack>
                <VStack gap={4} style={{ flex: "2 1 32rem", minWidth: 0 }}>
                  {selected ? (
                    <Section padding={5}>
                      <VStack gap={5}>
                        <RequestSummary request={selected} />
                        <Divider />
                        <Heading level={3}>Кандидаты на совпадение</Heading>
                        <Text type="supporting">
                          Оценки и контрольные приметы видны только сотрудникам.
                        </Text>
                        {(selected.candidates ?? []).length === 0 ? (
                          <Notice>
                            {selected.search_state === "pending"
                              ? "Ожидается фоновый поиск."
                              : selected.search_state === "error"
                                ? "Поиск временно недоступен. Результат ещё не получен; обработка повторится."
                                : selected.search_state === "degraded"
                                  ? "Проверен только лексический поиск. Смысловой поиск будет повторён."
                                  : "Подходящих кандидатов пока нет. Обращение остаётся активным."}
                          </Notice>
                        ) : (
                          <VStack gap={5}>
                            {selected.candidates?.map((c) => (
                              <CandidatePanel
                                key={c.id}
                                candidate={c}
                                closed={selected.status === "closed"}
                                busy={busy}
                                onAction={action}
                              />
                            ))}
                          </VStack>
                        )}
                        {selected.status !== "closed" && (
                          <form
                            onSubmit={async (e) => {
                              e.preventDefault();
                              setBusy(true);
                              setError("");
                              try {
                                setSelected(
                                  await api<LostRequest>(
                                    "/staff/requests/" +
                                      selected.id +
                                      "/clarifications",
                                    json("POST", { message: clarification }),
                                  ),
                                );
                                setClarification("");
                                setNotice(
                                  "Запрос уточнения добавлен в историю пассажира.",
                                );
                              } catch (e) {
                                setError(message(e));
                              } finally {
                                setBusy(false);
                              }
                            }}
                          >
                            <VStack gap={3}>
                              <TextArea
                                label="Запросить уточнение у пассажира"
                                description="Это сообщение увидит пассажир. Не включайте контрольные приметы находки."
                                value={clarification}
                                onChange={setClarification}
                                rows={3}
                                maxLength={800}
                              />
                              <HStack>
                                <Button
                                  label="Отправить запрос уточнения"
                                  variant="secondary"
                                  type="submit"
                                  isDisabled={
                                    busy || clarification.trim().length < 8
                                  }
                                />
                              </HStack>
                            </VStack>
                          </form>
                        )}
                        <Divider />
                        <Timeline request={selected} />
                      </VStack>
                    </Section>
                  ) : (
                    <Notice>
                      Выберите обращение слева, чтобы открыть кандидатов и
                      историю.
                    </Notice>
                  )}
                </VStack>
              </>
            ) : (
              <VStack width="100%" gap={3}>
                <Text type="supporting">
                  Находок: {items.total}. Контрольные приметы предназначены для
                  проверки владельца.
                </Text>
                <VStack as="ul">
                  {items.items.map((item) => (
                    <VStack
                      as="li"
                      key={item.id}
                      gap={3}
                      paddingBlock={5}
                      style={borderBottom}
                    >
                      <HStack justify="between" gap={3} wrap="wrap">
                        <Heading level={2}>
                          {item.code} — {item.title}
                        </Heading>
                        <Text weight="semibold">
                          {statusLabel[item.status]}
                        </Text>
                      </HStack>
                      <Text>{item.description}</Text>
                      <Text type="supporting">
                        Обнаружена: {dateLabel(item.found_date)},{" "}
                        {item.station?.name ?? "станция не установлена"}.
                        Зарегистрирована: {dateLabel(item.registered_at)}.
                      </Text>
                      <Text type="supporting">
                        Хранение: {item.storage_location}
                      </Text>
                      <Text weight="medium">
                        Контрольные сведения: {item.control_details}
                      </Text>
                    </VStack>
                  ))}
                </VStack>
                {!items.items.length && (
                  <Notice>
                    По этому запросу находок нет. Измените условия поиска.
                  </Notice>
                )}
              </VStack>
            )}
          </HStack>
          <HStack gap={3} wrap="wrap" vAlign="center">
            <Button
              label="Предыдущая страница"
              variant="secondary"
              isDisabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - 30))}
            />
            <Text type="supporting">
              {Math.min(offset + 1, page.total)}–
              {Math.min(offset + 30, page.total)} из {page.total}
            </Text>
            <Button
              label="Следующая страница"
              variant="secondary"
              isDisabled={offset + 30 >= page.total}
              onClick={() => setOffset(offset + 30)}
            />
          </HStack>
        </>
      )}
    </Frame>
  );
}

function CandidatePanel({
  candidate: c,
  closed,
  busy,
  onAction,
}: {
  candidate: Candidate;
  closed: boolean;
  busy: boolean;
  onAction: (cid: string, action: string, note?: string) => Promise<void>;
}) {
  const [note, setNote] = useState("");
  const item = c.item;
  const disabled = busy || closed || !c.current;
  return (
    <VStack gap={3} paddingBlock={5} style={borderBottom}>
      <HStack justify="between" gap={2} wrap="wrap">
        <Heading level={4}>
          {item.code} — {item.title}
        </Heading>
        <Text weight="semibold">{statusLabel[c.state]}</Text>
      </HStack>
      <Text>{item.description}</Text>
      <Text type="supporting">
        Обнаружена: {dateLabel(item.found_date)},{" "}
        {item.station?.name ?? "станция неизвестна"}
        {item.station ? " (" + item.station.line_name + ")" : ""}. Место
        хранения: {item.storage_location}.
      </Text>
      <Text type="supporting">{c.reasons.join(". ")}.</Text>
      {c.differences.length > 0 && (
        <Text color="accent">{c.differences.join(". ")}</Text>
      )}
      <Text type="supporting">
        Внутренний балл ранжирования: {c.rank_score.toFixed(3)}. Это не
        вероятность владения.
      </Text>
      <Notice>Контрольные сведения: {item.control_details}</Notice>
      {!c.current && !closed && (
        <Text color="accent">
          Данные изменились. Этот кандидат требует повторной проверки.
        </Text>
      )}
      {c.state === "checking" && !closed && (
        <TextArea
          label={"Результат проверки " + item.code}
          description="Опишите проверенные подтверждения. Сведения останутся в служебном журнале."
          value={note}
          onChange={setNote}
          rows={3}
          maxLength={1200}
        />
      )}
      {c.verification_note && (
        <Text type="supporting">Запись проверки: {c.verification_note}</Text>
      )}
      {!closed && (
        <HStack gap={2} wrap="wrap">
          {c.state === "proposed" && (
            <Button
              label={"Начать проверку " + item.code}
              variant="secondary"
              isDisabled={disabled || item.status !== "available"}
              onClick={() => onAction(c.id, "review")}
            />
          )}
          {c.state === "checking" && (
            <Button
              label={"Подтвердить принадлежность " + item.code}
              isDisabled={disabled || note.trim().length < 20}
              onClick={() => onAction(c.id, "confirm", note)}
            />
          )}
          {["proposed", "checking", "confirmed"].includes(c.state) &&
            item.status === "available" && (
              <Button
                label={"Отклонить " + item.code}
                variant="ghost"
                isDisabled={disabled}
                onClick={() => onAction(c.id, "reject")}
              />
            )}
          {c.state === "confirmed" && item.status === "available" && (
            <Button
              label={"Зарезервировать " + item.code}
              isDisabled={disabled}
              onClick={() => onAction(c.id, "reserve")}
            />
          )}
          {c.state === "confirmed" && c.reserved_for_this_request && (
            <Button
              label={"Оформить демо-выдачу " + item.code}
              isDisabled={disabled}
              onClick={() => onAction(c.id, "issue")}
            />
          )}
        </HStack>
      )}
    </VStack>
  );
}

function ItemForm({
  stations,
  onCreated,
}: {
  stations: Station[];
  onCreated: (item: Item) => void;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [control, setControl] = useState("");
  const [found, setFound] = useState(today());
  const [station, setStation] = useState("");
  const [storage, setStorage] = useState("Демонстрационное хранилище №1");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const key = useRef<{ payload: string; key: string } | null>(null);
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        setError("");
        setBusy(true);
        const payload = {
          title,
          description,
          control_details: control,
          found_date: found || null,
          station_id: station || null,
          storage_location: storage,
        };
        try {
          const item = await api<Item>(
            "/staff/items",
            json("POST", payload, commandKey(key, payload)),
          );
          key.current = null;
          onCreated(item);
        } catch (e) {
          setError(message(e));
        } finally {
          setBusy(false);
        }
      }}
    >
      <VStack gap={5}>
        <ErrorBox error={error} />
        <TextInput label="Краткое название" value={title} onChange={setTitle} />
        <TextArea
          label="Описание находки для поиска"
          description="Тип, цвет, материал и внешние особенности. Контрольные приметы укажите отдельно."
          value={description}
          onChange={setDescription}
          rows={4}
          maxLength={1200}
        />
        <DateField
          label="Дата обнаружения"
          value={found}
          onChange={setFound}
          optional
        />
        <Text type="supporting">
          Если дата неизвестна, оставьте поле пустым. Дата регистрации будет
          сохранена отдельно.
        </Text>
        <StationField
          stations={stations}
          value={station}
          onChange={setStation}
        />
        <TextInput
          label="Место хранения"
          value={storage}
          onChange={setStorage}
        />
        <TextArea
          label="Контрольные приметы"
          description="Вымышленные сведения для проверки принадлежности. Они не попадут в ответ пассажиру или поисковую проекцию."
          value={control}
          onChange={setControl}
          rows={3}
          maxLength={1200}
        />
        <HStack>
          <Button
            label={busy ? "Сохраняем…" : "Зарегистрировать и запустить поиск"}
            type="submit"
            isDisabled={
              busy ||
              title.trim().length < 3 ||
              description.trim().length < 8 ||
              control.trim().length < 5 ||
              storage.trim().length < 3
            }
          />
        </HStack>
      </VStack>
    </form>
  );
}
