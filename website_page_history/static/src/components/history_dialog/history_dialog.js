/** @odoo-module **/

import { Component, useState, markup, onWillStart } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class WebsiteHistoryDialog extends Component {
    static template = "website_page_history.HistoryDialog";
    static components = { Dialog };
    static props = {
        pageId: { type: [Number, Boolean], optional: true },
        viewId: { type: [Number, Boolean], optional: true },
        pageName: { type: String, optional: true },
        websiteId: { type: [Number, Boolean], optional: true },
        path: { type: String, optional: true },
        lang: { type: String, optional: true },
        historyMetadata: { type: Array, optional: true },
        currentContent: { type: String, optional: true },
        close: { type: Function },
    };

    setup() {
        this.title = this.props.pageName ? _t("History: %s", this.props.pageName) : _t("History");
        this.size = "fullscreen";
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.website = useService("website");

        this.state = useState({
            revisionsData: this.props.historyMetadata || [],
            selectedRevisionId: null,
            currentView: "content", // "content" or "comparison"
            revisionContent: null,
            revisionComparison: null,
            loading: false,
            restoring: false,
        });

        onWillStart(async () => {
            if (this.state.revisionsData.length > 0) {
                const firstRev = this.state.revisionsData[0];
                await this.selectRevision(firstRev.revision_id);
            }
        });
    }

    async selectRevision(revisionId) {
        this.state.selectedRevisionId = revisionId;
        this.state.loading = true;
        try {
            const details = await this.orm.call(
                "website.page",
                "get_page_history_revision_details",
                [revisionId],
                { page_id: this.props.pageId }
            );
            this.state.revisionContent = markup(details.content || _t("<p class='text-muted'>No content available</p>"));
            this.state.revisionComparison = markup(details.comparison || _t("<p class='text-muted'>No differences detected with current version.</p>"));
        } catch (err) {
            this.state.revisionContent = markup(`<div class="alert alert-danger">${err.message || _t("Error loading revision details")}</div>`);
            this.state.revisionComparison = this.state.revisionContent;
        } finally {
            this.state.loading = false;
        }
    }

    async restoreRevision() {
        if (!this.state.selectedRevisionId) {
            return;
        }
        this.state.restoring = true;
        try {
            await this.orm.call(
                "website.page",
                "action_restore_revision",
                [this.state.selectedRevisionId],
                { page_id: this.props.pageId }
            );
            this.notification.add(_t("Page version restored successfully."), {
                type: "success",
            });
            this.props.close();
            if (this.website) {
                this.website.goToWebsite({
                    websiteId: this.props.websiteId,
                    path: this.props.path,
                });
            }
        } catch (err) {
            this.notification.add(err.message || _t("Failed to restore page version."), {
                type: "danger",
            });
        } finally {
            this.state.restoring = false;
        }
    }
}
