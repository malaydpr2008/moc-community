import en from "../../messages/en.json";
import hi from "../../messages/hi.json";

/** Both languages of the printed list, whatever the site's language. Read it in server pages only. */
export const printMessages = { en: en.participantPrint, hi: hi.participantPrint };

export type PrintMessages = typeof printMessages;
