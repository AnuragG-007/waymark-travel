import "./style.css";
export const metadata = {title: "Waymark | Worldwide trip planner", description: "Plan and revise city breaks around the world."};
export default function Layout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body><a className="skip" href="#main">Skip to planner</a>{children}</body></html>;
}
