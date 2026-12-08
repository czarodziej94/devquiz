import Link from "next/link";
import styles from "./admin.module.css";

// Navigation only. The access guard lives in every page (`requireAdmin`), because a layout is
// not re-rendered when moving between sibling pages and so cannot be relied on to guard them.
export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <div className={styles.wide}>
      <nav className={styles.nav} aria-label="Panel admina">
        <Link href="/admin/questions">Pytania</Link>
        <Link href="/admin/reports">Zgłoszenia</Link>
        <Link href="/admin/categories">Kategorie</Link>
        <Link href="/admin/users">Nicki</Link>
      </nav>
      {children}
    </div>
  );
}
