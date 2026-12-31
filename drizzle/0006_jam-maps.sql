CREATE TABLE "jam_maps" (
	"unique_id" text NOT NULL,
	"recording_id" text NOT NULL,
	"source" text NOT NULL,
	"recording_url" text NOT NULL,
	"engine" text NOT NULL,
	"duration_sec" double precision NOT NULL,
	"song_offset_sec" double precision NOT NULL,
	"energy" smallint[] NOT NULL,
	"jam_start_sec" double precision,
	"jam_start_low" double precision,
	"jam_start_high" double precision,
	"jam_confidence" double precision,
	"return_sec" double precision,
	"peak_sec" double precision,
	"changes" jsonb NOT NULL,
	"versions_compared" integer NOT NULL,
	"score" double precision,
	"imported_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "jam_maps_unique_id_recording_id_pk" PRIMARY KEY("unique_id","recording_id")
);
--> statement-breakpoint
ALTER TABLE "jam_maps" ENABLE ROW LEVEL SECURITY;--> statement-breakpoint
ALTER TABLE "jam_maps" ADD CONSTRAINT "jam_maps_unique_id_performances_unique_id_fk" FOREIGN KEY ("unique_id") REFERENCES "public"."performances"("unique_id") ON DELETE cascade ON UPDATE no action;