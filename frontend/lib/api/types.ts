import type { components } from "./schema";

// Friendly aliases for generated schema types; never hand-write API shapes.
export type Category = components["schemas"]["CategoryOut"];
export type Track = components["schemas"]["TrackOut"];
export type GameState = components["schemas"]["GameStateOut"];
export type Question = components["schemas"]["QuestionOut"];
export type AnswerResult = components["schemas"]["AnswerOut"];
export type Me = components["schemas"]["MeOut"];
export type MeReviews = components["schemas"]["MeReviewsOut"];
export type ReportReason = components["schemas"]["ReportReason"];
export type MeStats = components["schemas"]["MeStatsOut"];
export type Lifeline = components["schemas"]["Lifeline"];
export type LeaderboardPage = components["schemas"]["LeaderboardOut"];
export type LeaderboardEntry = components["schemas"]["LeaderboardEntryOut"];

// Admin API (only served to accounts with is_admin).
export type QuestionStatus = components["schemas"]["QuestionStatus"];
export type AdminQuestionList = components["schemas"]["QuestionList"];
export type AdminQuestionItem = components["schemas"]["QuestionListItem"];
export type AdminQuestionDetail = components["schemas"]["QuestionDetail"];
export type AdminTranslation = components["schemas"]["TranslationOut"];
export type AdminReportItem = components["schemas"]["ReportItem"];
export type AdminCategory = components["schemas"]["AdminCategory"];

// Question of the day (public).
export type DailyQuestion = components["schemas"]["DailyQuestionOut"];
export type DailyAnswer = components["schemas"]["DailyAnswerOut"];
