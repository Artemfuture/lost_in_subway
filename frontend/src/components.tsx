import {
  useEffect,
  useState,
  type ComponentProps,
  type CSSProperties,
  type ReactNode,
} from "react";
import { Theme } from "@astryxdesign/core/theme";
import { VStack, HStack } from "@astryxdesign/core/Layout";
import { Center } from "@astryxdesign/core/Center";
import { Section } from "@astryxdesign/core/Section";
import { Text, Heading } from "@astryxdesign/core/Text";
import { Button as CoreButton } from "@astryxdesign/core/Button";
import { TextInput } from "@astryxdesign/core/TextInput";
import { TextArea } from "@astryxdesign/core/TextArea";
import { Field } from "@astryxdesign/core/Field";
import { Divider } from "@astryxdesign/core/Divider";
import { makeApi, message } from "./api";
import { metroTheme } from "./theme";
import type {
  LostRequest,
  Portal,
  RequestPayload,
  Station,
  User,
} from "./types";
export { VStack, HStack, Section, Text, Heading, TextInput, TextArea, Divider };
export function Button(props: ComponentProps<typeof CoreButton>) {
  return <CoreButton variant="primary" {...props} />;
}

export const inputStyle: CSSProperties = {
  width: "100%",
  boxSizing: "border-box",
  minHeight: "var(--spacing-10)",
  padding: "var(--spacing-3)",
  border:
    "thin solid color-mix(in srgb, var(--color-text-secondary) 40%, transparent)",
  borderRadius: "var(--radius-container)",
  background: "var(--color-background-surface)",
  color: "var(--color-text-primary)",
  font: "inherit",
};
export const borderBottom: CSSProperties = {
  borderBottom:
    "thin solid color-mix(in srgb, var(--color-text-secondary) 25%, transparent)",
};
export const statusLabel: Record<string, string> = {
  accepted: "Принято",
  searching: "В поиске",
  needs_verification: "Требуется проверка",
  closed: "Закрыто",
  available: "На хранении",
  reserved: "Зарезервировано",
  issued: "Выдано",
  proposed: "Предложен",
  checking: "Проверяется",
  rejected: "Отклонён",
  confirmed: "Принадлежность проверена",
  stale: "Устарел",
};
export function dateLabel(value: string | null) {
  return value
    ? new Date(
        value.length === 10 ? value + "T12:00:00+03:00" : value,
      ).toLocaleDateString("ru-RU", { timeZone: "Europe/Moscow" })
    : "Не установлена";
}
export function today() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Moscow",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

export function ErrorBox({ error }: { error: string }) {
  return error ? (
    <VStack
      role="alert"
      padding={3}
      style={{
        borderInlineStart: "var(--spacing-1) solid var(--color-accent)",
      }}
    >
      <Text>{error}</Text>
    </VStack>
  ) : null;
}
export function Notice({ children }: { children: ReactNode }) {
  return (
    <VStack
      padding={3}
      role="status"
      style={{
        background: "var(--color-background-body)",
        borderRadius: "var(--radius-container)",
      }}
    >
      <Text type="supporting">{children}</Text>
    </VStack>
  );
}

export function Frame({
  children,
  wide = false,
}: {
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <Center axis="horizontal">
      <VStack width="100%" hAlign="center">
        <Section
          width="100%"
          maxWidth={wide ? 1280 : 800}
          padding={6}
          paddingBlock={10}
          variant="transparent"
        >
          <VStack gap={6}>{children}</VStack>
        </Section>
      </VStack>
    </Center>
  );
}

export function AppGate({
  portal,
  children,
}: {
  portal: Portal;
  children: (user: User) => ReactNode;
}) {
  const api = makeApi(portal);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    api<User>("/auth/" + portal + "/me", { signal: controller.signal })
      .then(setUser)
      .catch(() => {})
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    const expired = () => {
      setSessionExpired(true);
      setUser(null);
    };
    window.addEventListener("session-expired:" + portal, expired);
    return () => {
      controller.abort();
      window.removeEventListener("session-expired:" + portal, expired);
    };
  }, [portal]);
  async function logout() {
    try {
      await api("/auth/" + portal + "/logout", { method: "POST" });
      setUser(null);
      setSessionExpired(false);
    } catch (error) {
      window.alert(message(error));
    }
  }
  return (
    <Theme theme={metroTheme} mode="light">
      <VStack
        minHeight="100dvh"
        style={{ background: "var(--color-background-body)" }}
      >
        <Section padding={4} dividers={["bottom"]}>
          <HStack gap={3} wrap="wrap" justify="between" vAlign="center">
            <HStack gap={3} vAlign="center">
              <Text type="large" weight="bold" color="accent">
                Бюро находок
              </Text>
              <Text type="supporting">
                {portal === "staff"
                  ? "Кабинет сотрудника"
                  : "Помощь пассажирам"}
              </Text>
            </HStack>
            {user ? (
              <HStack gap={3} vAlign="center">
                <Text type="supporting">{user.display_name}</Text>
                <Button label="Выйти" variant="ghost" onClick={logout} />
              </HStack>
            ) : (
              <Text type="supporting">Демонстрационный сервис</Text>
            )}
          </HStack>
        </Section>
        <main>
          {loading ? (
            <Frame>
              <Text>Проверяем вход…</Text>
            </Frame>
          ) : user ? (
            children(user)
          ) : (
            <LoginForm
              portal={portal}
              onLogin={(user) => {
                setSessionExpired(false);
                setUser(user);
              }}
              expired={sessionExpired}
            />
          )}
        </main>
        <VStack as="footer" padding={5} hAlign="center">
          <Text type="supporting">
            Все вещи и обращения в этом демо вымышленные. Сервис не выполняет
            реальную выдачу.
          </Text>
        </VStack>
      </VStack>
    </Theme>
  );
}

function LoginForm({
  portal,
  onLogin,
  expired,
}: {
  portal: Portal;
  onLogin: (user: User) => void;
  expired: boolean;
}) {
  const [username, setUsername] = useState(
    portal === "staff" ? "operator" : "anna",
  );
  const [password, setPassword] = useState("metro-demo-2026");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Frame>
      <Heading level={1}>
        {portal === "staff"
          ? "Рабочее место бюро находок"
          : "Потеряли вещь в метро?"}
      </Heading>
      <Text as="p">
        {portal === "staff"
          ? "Войдите, чтобы работать с обращениями и синтетическими находками."
          : "Опишите потерю — мы сохраним обращение и проверим поступившие находки. Если вещь появится позже, поиск продолжится."}
      </Text>
      <Section padding={6}>
        {expired && (
          <Notice>
            Время сессии истекло. Войдите снова. Несохранённые изменения формы
            не восстановятся.
          </Notice>
        )}
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            try {
              onLogin(
                await makeApi(portal)<User>("/auth/" + portal + "/login", {
                  method: "POST",
                  body: JSON.stringify({ username, password }),
                }),
              );
            } catch (e) {
              setError(message(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          <VStack gap={4}>
            <Heading level={2}>Вход в демо</Heading>
            <ErrorBox error={error} />
            <TextInput
              label="Имя пользователя"
              value={username}
              onChange={setUsername}
              autoComplete="username"
            />
            <TextInput
              label="Пароль"
              type="password"
              value={password}
              onChange={setPassword}
              autoComplete="current-password"
            />
            <Button
              label={busy ? "Входим…" : "Войти"}
              type="submit"
              isDisabled={busy}
            />
            <Text type="supporting">
              {portal === "staff"
                ? "Учётная запись: operator."
                : "Учётные записи: anna и ivan."}{" "}
              Пароль: metro-demo-2026. Данные для входа подготовлены только для
              локального показа.
            </Text>
          </VStack>
        </form>
      </Section>
    </Frame>
  );
}

export function DateField({
  label,
  value,
  onChange,
  optional = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  optional?: boolean;
}) {
  const id = "date-" + label.replaceAll(" ", "-");
  return (
    <Field label={label} inputID={id} width="100%" isOptional={optional}>
      <input
        id={id}
        type="date"
        value={value}
        max={today()}
        required={!optional}
        onChange={(e) => onChange(e.target.value)}
        style={inputStyle}
      />
    </Field>
  );
}

export function StationField({
  stations,
  value,
  onChange,
}: {
  stations: Station[];
  value: string;
  onChange: (value: string) => void;
}) {
  const id = "station-select";
  const groups = new Map<string, Station[]>();
  for (const s of stations)
    groups.set(s.line_name, [...(groups.get(s.line_name) ?? []), s]);
  return (
    <Field
      label="Станция"
      inputID={id}
      description="Укажите место потери или обнаружения. Другая станция не исключает совпадение."
    >
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        style={inputStyle}
      >
        <option value="">Не знаю / не помню станцию</option>
        {[...groups].map(([line, rows]) => (
          <optgroup key={line} label={line}>
            {rows.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} — {s.line_name}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </Field>
  );
}

export function RequestForm({
  stations,
  initial,
  onSave,
  onCancel,
}: {
  stations: Station[];
  initial?: LostRequest;
  onSave: (payload: RequestPayload) => Promise<void>;
  onCancel?: () => void;
}) {
  const [description, setDescription] = useState(initial?.description ?? "");
  const [from, setFrom] = useState(initial?.lost_from ?? today());
  const [to, setTo] = useState(initial?.lost_to ?? today());
  const [approx, setApprox] = useState(
    initial ? initial.lost_from !== initial.lost_to : false,
  );
  const [station, setStation] = useState(initial?.station_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  function example() {
    setDescription(
      "Потеряла чёрный рюкзак с оранжевой лисой на кармане, молнии серые.",
    );
    setFrom("2026-12-01");
    setTo("2026-12-01");
    setApprox(false);
    setStation(
      stations.find((s) => s.name === "Сокольники" && s.line_id === "1")?.id ??
        "",
    );
  }
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        setError("");
        if (description.trim().length < 8) {
          setError("Опишите вещь подробнее: от 8 символов");
          return;
        }
        if (approx && to < from) {
          setError("Конец интервала не может быть раньше начала");
          return;
        }
        setBusy(true);
        try {
          await onSave({
            description: description.trim(),
            lost_from: from,
            lost_to: approx ? to : from,
            station_id: station || null,
          });
        } catch (e) {
          setError(message(e));
        } finally {
          setBusy(false);
        }
      }}
    >
      <VStack gap={5}>
        <ErrorBox error={error} />
        <TextArea
          label="Описание потерянной вещи"
          description="Цвет, марка, материал и заметные особенности помогут поиску. Не указывайте пароли и платёжные данные."
          value={description}
          onChange={setDescription}
          rows={5}
          maxLength={1200}
        />
        {!initial && (
          <HStack>
            <Button
              label="Заполнить пример с рюкзаком"
              variant="ghost"
              onClick={example}
            />
          </HStack>
        )}
        <DateField
          label={approx ? "Потеряно не раньше" : "Дата потери"}
          value={from}
          onChange={setFrom}
        />
        <label>
          <HStack gap={2} vAlign="center">
            <input
              type="checkbox"
              checked={approx}
              onChange={(e) => {
                setApprox(e.target.checked);
                if (to < from) setTo(from);
              }}
            />
            <Text>Не помню точную дату</Text>
          </HStack>
        </label>
        {approx && (
          <DateField label="Потеряно не позже" value={to} onChange={setTo} />
        )}
        <StationField
          stations={stations}
          value={station}
          onChange={setStation}
        />
        <HStack gap={3} wrap="wrap">
          <Button
            label={
              busy
                ? "Сохраняем…"
                : initial
                  ? "Сохранить дополнение"
                  : "Отправить обращение"
            }
            type="submit"
            isDisabled={busy}
          />
          {onCancel && (
            <Button
              label="Не изменять"
              variant="ghost"
              onClick={onCancel}
              isDisabled={busy}
            />
          )}
        </HStack>
        <Text type="supporting">
          После сохранения вы получите номер обращения. Совпадения проверяет
          сотрудник; поиск продолжается и по новым находкам.
        </Text>
      </VStack>
    </form>
  );
}

export function RequestSummary({ request: r }: { request: LostRequest }) {
  return (
    <VStack gap={2}>
      <HStack justify="between" gap={2} wrap="wrap">
        <Heading level={2}>{r.number}</Heading>
        <Text weight="semibold" color="accent">
          {statusLabel[r.status] ?? r.status}
          {r.closed_reason === "returned"
            ? " — возврат оформлен"
            : r.closed_reason === "cancelled"
              ? " — отменено"
              : ""}
        </Text>
      </HStack>
      <Text as="p">{r.description}</Text>
      <Text type="supporting">
        Потеряно: {dateLabel(r.lost_from)}
        {r.lost_to !== r.lost_from ? " — " + dateLabel(r.lost_to) : ""}.
        Станция: {r.station?.name ?? "не указана"}
        {r.station ? " (" + r.station.line_name + ")" : ""}.
      </Text>
      {r.status !== "closed" && (
        <Notice>
          {r.search_state === "error"
            ? "Поиск временно недоступен. Обращение сохранено, обработка будет повторена."
            : r.search_state === "degraded"
              ? "Обращение сохранено. Часть поисковых возможностей временно недоступна, проверка продолжится."
              : r.search_state === "pending"
                ? "Обращение сохранено и ожидает обработки."
                : "Поиск выполнен. Обращение остаётся активным до завершения проверки или вашей отмены."}
        </Notice>
      )}
    </VStack>
  );
}

export function Timeline({ request }: { request: LostRequest }) {
  return (
    <VStack gap={3}>
      <Heading level={3}>История обращения</Heading>
      <VStack as="ol" gap={3}>
        {request.history.map((event) => (
          <VStack
            as="li"
            key={event.id}
            gap={1}
            paddingBlock={2}
            style={borderBottom}
          >
            <Text type="supporting">
              {new Date(event.created_at).toLocaleString("ru-RU", {
                timeZone: "Europe/Moscow",
              })}
            </Text>
            <Text>{event.message}</Text>
          </VStack>
        ))}
      </VStack>
    </VStack>
  );
}
