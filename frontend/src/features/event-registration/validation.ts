export type FieldName = "firstName" | "lastName" | "email" | "phone" | "category";
export type FieldErrors = Partial<Record<FieldName, string>>;

const atom = "[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+";
const label = "[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?";
const mailbox = new RegExp(`^${atom}(?:\\.${atom})*@${label}(?:\\.${label})*$`);

export function fieldError(name: FieldName, input: string): string | undefined {
  const value = input.trim();
  if (!value) return "Заполните это поле.";
  if (/[\uD800-\uDFFF]/u.test(value)) return "Введите корректный текст.";
  if (value.includes("\0")) return "Введите текст без управляющих символов.";
  if (name === "email") {
    if (value.length > 254 || !mailbox.test(value)) return "Проверьте адрес электронной почты.";
  } else if (name === "phone") {
    const digits = value.replace(/\D/g, "").length;
    if (!/^\+?[0-9 ()-]+$/.test(value) || digits < 7 || digits > 15) return "Введите номер от 7 до 15 цифр.";
  } else if (Array.from(value).length > 100) {
    return "Введите не более 100 символов.";
  }
}
