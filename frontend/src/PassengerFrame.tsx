// Frame adapted from Astryx contact-form: centered column, 800 width, padding6/block10.
import { useEffect, useRef, useState } from "react";
import { makeApi, json, commandKey, message } from "./api";
import {
  AppGate,
  Button,
  Divider,
  ErrorBox,
  Frame,
  Heading,
  HStack,
  RequestForm,
  RequestSummary,
  Section,
  Text,
  Timeline,
  VStack,
  borderBottom,
  statusLabel,
} from "./components";
import type { LostRequest, Page, Station } from "./types";

const api = makeApi("passenger");
export default function PassengerApp() {
  return <AppGate portal="passenger">{() => <PassengerWorkspace />}</AppGate>;
}

function PassengerWorkspace() {
  const [stations, setStations] = useState<Station[]>([]);
  const [requests, setRequests] = useState<LostRequest[]>([]);
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<LostRequest | null>(null);
  const [mode, setMode] = useState<"new" | "detail" | "edit">("new");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [cancelPrompt, setCancelPrompt] = useState(false);
  const key = useRef<{ payload: string; key: string } | null>(null);
  const selectionEpoch = useRef(0);
  async function refresh(nextOffset = offset) {
    const page = await api<Page<LostRequest>>(
      "/requests?limit=20&offset=" + nextOffset,
    );
    setRequests(page.items);
    setTotal(page.total);
  }
  function acceptDetail(r: LostRequest) {
    setSelected(r);
    setRequests((rows) => rows.map((old) => (old.id === r.id ? r : old)));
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
    const c = new AbortController();
    api<Page<LostRequest>>("/requests?limit=20&offset=" + offset, {
      signal: c.signal,
    })
      .then((p) => {
        setRequests(p.items);
        setTotal(p.total);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(message(e));
      });
    return () => c.abort();
  }, [offset]);
  useEffect(() => {
    if (mode !== "detail" || !selected || selected.status === "closed") return;
    const c = new AbortController();
    const epoch = selectionEpoch.current;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible")
        api<LostRequest>("/requests/" + selected.id, { signal: c.signal })
          .then((r) => {
            if (!c.signal.aborted && selectionEpoch.current === epoch)
              acceptDetail(r);
          })
          .catch((e) => {
            if (!c.signal.aborted) setError(message(e));
          });
    }, 5000);
    return () => {
      clearInterval(timer);
      c.abort();
    };
  }, [selected?.id, selected?.status, mode]);
  async function select(r: LostRequest) {
    if (busy) return;
    const epoch = ++selectionEpoch.current;
    setError("");
    setCancelPrompt(false);
    setMode("detail");
    setSelected(r);
    try {
      const detail = await api<LostRequest>("/requests/" + r.id);
      if (selectionEpoch.current === epoch) acceptDetail(detail);
    } catch (e) {
      if (selectionEpoch.current === epoch) setError(message(e));
    }
  }
  async function cancel() {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      setSelected(
        await api<LostRequest>(
          "/requests/" + selected.id + "/cancel",
          json("POST", { version: selected.version }),
        ),
      );
      setCancelPrompt(false);
      await refresh();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Frame>
      <HStack justify="between" gap={3} wrap="wrap">
        <VStack gap={2}>
          <Heading level={1}>Обращение о потерянной вещи</Heading>
          <Text color="secondary">
            Опишите потерю. Мы проверим находки, в том числе с других станций.
          </Text>
        </VStack>
        {mode !== "new" && (
          <Button
            label="Новое обращение"
            onClick={() => {
              setMode("new");
              ++selectionEpoch.current;
              setSelected(null);
              setError("");
              setCancelPrompt(false);
            }}
          />
        )}
      </HStack>
      <ErrorBox error={error} />
      <Section padding={6}>
        {mode === "new" ? (
          <VStack gap={5}>
            <Heading level={2}>Что вы потеряли?</Heading>
            <RequestForm
              stations={stations}
              onSave={async (payload) => {
                const created = await api<LostRequest>(
                  "/requests",
                  json("POST", payload, commandKey(key, payload)),
                );
                key.current = null;
                ++selectionEpoch.current;
                setOffset(0);
                setSelected(created);
                setMode("detail");
                await refresh(0);
              }}
            />
          </VStack>
        ) : (
          selected && (
            <VStack gap={5}>
              <RequestSummary request={selected} />
              <Divider />
              {mode === "edit" ? (
                <RequestForm
                  key={selected.id + selected.version}
                  stations={stations}
                  initial={selected}
                  onCancel={() => setMode("detail")}
                  onSave={async (payload) => {
                    setSelected(
                      await api<LostRequest>(
                        "/requests/" + selected.id,
                        json("PATCH", {
                          ...payload,
                          version: selected.version,
                        }),
                      ),
                    );
                    setMode("detail");
                    await refresh();
                  }}
                />
              ) : (
                <>
                  {selected.status !== "closed" && (
                    <HStack gap={3} wrap="wrap">
                      <Button
                        label="Дополнить описание"
                        variant="secondary"
                        onClick={() => setMode("edit")}
                      />
                      <Button
                        label="Отменить обращение"
                        variant="ghost"
                        onClick={() => setCancelPrompt(true)}
                      />
                      <Button
                        label="Обновить статус"
                        variant="ghost"
                        onClick={() => select(selected)}
                      />
                    </HStack>
                  )}
                  {cancelPrompt && (
                    <VStack gap={3}>
                      <Text>
                        Отменить {selected.number}? Поиск по этому обращению
                        остановится.
                      </Text>
                      <HStack gap={2} wrap="wrap">
                        <Button
                          label="Да, отменить обращение"
                          variant="destructive"
                          isDisabled={busy}
                          onClick={cancel}
                        />
                        <Button
                          label="Продолжить поиск"
                          variant="secondary"
                          onClick={() => setCancelPrompt(false)}
                        />
                      </HStack>
                    </VStack>
                  )}
                  <Timeline request={selected} />
                </>
              )}
            </VStack>
          )
        )}
      </Section>
      <VStack gap={3}>
        <Heading level={2}>Мои обращения</Heading>
        {requests.length === 0 ? (
          <Text color="secondary">
            Ваши обращения появятся здесь после отправки.
          </Text>
        ) : (
          <VStack as="ul">
            {requests.map((r) => (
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
                    variant="ghost"
                    onClick={() => select(r)}
                  />
                  <Text type="supporting">{statusLabel[r.status]}</Text>
                </HStack>
                <Text maxLines={2}>{r.description}</Text>
              </VStack>
            ))}
          </VStack>
        )}
        {total > 20 && (
          <HStack gap={3} wrap="wrap" vAlign="center">
            <Button
              label="Предыдущие обращения"
              variant="secondary"
              isDisabled={offset === 0 || busy}
              onClick={() => setOffset(Math.max(0, offset - 20))}
            />
            <Text type="supporting">
              {offset + 1}–{Math.min(offset + 20, total)} из {total}
            </Text>
            <Button
              label="Следующие обращения"
              variant="secondary"
              isDisabled={offset + 20 >= total || busy}
              onClick={() => setOffset(offset + 20)}
            />
          </HStack>
        )}
      </VStack>
    </Frame>
  );
}
