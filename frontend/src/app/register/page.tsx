import { RegisterForm } from "./register-form";

export default async function RegisterPage({
  searchParams,
}: {
  searchParams: Promise<{ invite?: string | string[] }>;
}) {
  const params = await searchParams;
  const rawToken = Array.isArray(params.invite) ? params.invite[0] : params.invite;
  return <RegisterForm initialToken={rawToken ?? ""} />;
}
