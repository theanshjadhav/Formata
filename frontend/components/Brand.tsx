import Link from "next/link";
import s from "@/components/landing/landing.module.css";

export default function Brand() {
  return (
    <Link className={s.brand} href="/" aria-label="Formata home">
      <svg
        width="33"
        height="34"
        viewBox="0 0 34 34"
        fill="currentColor"
        aria-hidden="true"
      >
        <path d="M2 3h32l-6 8H2zm0 11h24l-6 8H2zm0 11h12l-6 8H2z" />
      </svg>
      Formata
    </Link>
  );
}
