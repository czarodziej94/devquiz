import Link from "next/link";
import { getCurrentUser } from "@/lib/auth";
import { LogoutButton } from "./LogoutButton";
import styles from "./UserBar.module.css";

// Server Component: decides on the server what to show, so there is no "logged out" flash.
export async function UserBar() {
  const user = await getCurrentUser();
  if (!user) {
    return (
      <nav className={styles.bar}>
        <Link href="/login">Zaloguj się</Link>
      </nav>
    );
  }
  return (
    <nav className={styles.bar}>
      {user.is_admin && <Link href="/admin">Panel</Link>}
      {user.display_name ? (
        <Link href="/profile">{user.display_name}</Link>
      ) : (
        <Link href="/welcome">Wybierz nick</Link>
      )}
      <LogoutButton />
    </nav>
  );
}
